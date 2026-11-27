import json
import os
import shutil
import re
from collections import Counter
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

import models
from auth import ensure_demo_student, get_current_student, create_token, verify_password
from database import Base, engine, ensure_sqlite_compatibility, get_db
from ingestion import UPLOAD_EXTENSIONS, chunk_pages, extract_text, sha256_file
from rag_engine import GeminiRequestError, ai_status, citations, generate_json, generate_text, index_chunk, missing_context_message, retrieve

ensure_sqlite_compatibility()
Base.metadata.create_all(bind=engine)
UPLOAD_DIR = Path(__file__).resolve().parent / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="GapFinder AI")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(GeminiRequestError)
async def handle_gemini_request_error(request: Request, exc: GeminiRequestError):
    return JSONResponse(status_code=502, content={"detail": str(exc)})


class LoginRequest(BaseModel):
    email: str
    password: str


class RevisionRequest(BaseModel):
    hours_per_day: float = 2
    days_until_exam: int = 7
    exam_date: str | None = None


class QuizSubmission(BaseModel):
    question_id: int
    answer: str


class SubmitRequest(BaseModel):
    topic_id: int
    difficulty: str = "medium"
    answers: list[QuizSubmission]


class TopicUpdate(BaseModel):
    name: str | None = None
    unit: str | None = None
    subtopic: str | None = None
    description: str | None = None


class PastPaperMappingUpdate(BaseModel):
    topic_id: int


@app.on_event("startup")
def startup():
    db = next(get_db())
    try:
        ensure_demo_student(db)
    finally:
        db.close()


@app.get("/")
def home():
    return {"message": "GapFinder AI Backend is Running!"}


@app.get("/health")
def health():
    return {"status": "healthy", "ai": ai_status()}


@app.post("/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    ensure_demo_student(db)
    student = db.query(models.Student).filter(models.Student.email == payload.email.lower()).first()
    if not student or not verify_password(payload.password, student.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return {"access_token": create_token(student.id), "token_type": "bearer", "student": {"id": student.id, "name": student.name, "email": student.email}}


@app.post("/auth/logout")
def logout():
    return {"message": "Logged out"}


@app.get("/api/me")
def me(student: models.Student = Depends(get_current_student)):
    return {"id": student.id, "name": student.name, "email": student.email}


@app.post("/api/documents/upload")
def upload_document(
    document_type: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    student: models.Student = Depends(get_current_student),
):
    if document_type not in UPLOAD_EXTENSIONS:
        raise HTTPException(status_code=400, detail="document_type must be syllabus, study, or past_paper")

    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in UPLOAD_EXTENSIONS[document_type]:
        raise HTTPException(status_code=400, detail=f"Unsupported file type. Allowed: {', '.join(sorted(UPLOAD_EXTENSIONS[document_type]))}")

    safe_name = f"{student.id}_{os.urandom(8).hex()}_{Path(file.filename).name}"
    destination = UPLOAD_DIR / safe_name
    with destination.open("wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    file_hash = sha256_file(destination)
    existing = db.query(models.Document).filter(models.Document.student_id == student.id, models.Document.file_hash == file_hash).first()
    if existing:
        destination.unlink(missing_ok=True)
        return {"duplicate": True, "document": document_to_dict(existing)}

    document = models.Document(student_id=student.id, filename=file.filename, stored_name=safe_name, document_type=document_type, file_size=destination.stat().st_size, file_hash=file_hash, status="processed")
    db.add(document)
    db.commit()
    db.refresh(document)

    try:
        pages = extract_text(destination)
        for chunk in chunk_pages(pages):
            db_chunk = models.DocumentChunk(document_id=document.id, student_id=student.id, filename=document.filename, document_type=document_type, page_number=chunk["page_number"], content=chunk["content"])
            db.add(db_chunk)
            db.flush()
            index_chunk(
                f"chunk-{db_chunk.id}",
                chunk["content"],
                {"student_id": str(student.id), "document_type": document_type, "filename": document.filename, "page_number": chunk["page_number"] or 1, "topic": ""},
            )
        db.commit()
    except Exception as exc:
        document.status = "error"
        document.error_message = str(exc)
        db.commit()

    return {"duplicate": False, "document": document_to_dict(document)}


@app.get("/api/documents")
def list_documents(db: Session = Depends(get_db), student: models.Student = Depends(get_current_student)):
    documents = db.query(models.Document).filter(models.Document.student_id == student.id).order_by(models.Document.created_at.desc()).all()
    return [document_to_dict(document) for document in documents]


@app.delete("/api/documents/{document_id}")
def delete_document(document_id: int, db: Session = Depends(get_db), student: models.Student = Depends(get_current_student)):
    document = db.query(models.Document).filter(models.Document.id == document_id, models.Document.student_id == student.id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    (UPLOAD_DIR / document.stored_name).unlink(missing_ok=True)
    db.delete(document)
    db.commit()
    return {"message": "Document deleted"}


def document_to_dict(document):
    return {"id": document.id, "filename": document.filename, "document_type": document.document_type, "file_size": document.file_size, "status": document.status, "error_message": document.error_message, "created_at": document.created_at.isoformat() if document.created_at else None}


@app.post("/api/syllabus/{document_id}/extract")
def extract_syllabus(document_id: int, db: Session = Depends(get_db), student: models.Student = Depends(get_current_student)):
    document = db.query(models.Document).filter(models.Document.id == document_id, models.Document.student_id == student.id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    hits = retrieve(student.id, "syllabus units modules topics subtopics", document_type="syllabus", limit=12)
    if not hits:
        raise HTTPException(status_code=400, detail="No readable text was found in this syllabus")

    source = "\n\n".join([f"Source: {h['filename']} page {h['page_number']}\n{h['text']}" for h in hits])
    prompt = f"""Extract only topics explicitly present in this syllabus. Return JSON: {{\"topics\":[{{\"unit\":\"...\",\"name\":\"...\",\"subtopic\":\"... or null\",\"description\":\"...\"}}]}}. Do not invent content. Use only the source below.\n\n{source}"""
    result = generate_json(prompt)
    if not result:
        raise HTTPException(status_code=503, detail="AI topic extraction is unavailable. Configure GEMINI_API_KEY and try again.")

    created = 0
    for item in result.get("topics", []):
        name = str(item.get("name", "")).strip()
        if not name:
            continue
        existing = db.query(models.Topic).filter(models.Topic.student_id == student.id, models.Topic.name.ilike(name)).first()
        if existing:
            continue
        db.add(models.Topic(student_id=student.id, name=name, unit=item.get("unit"), subtopic=item.get("subtopic"), description=item.get("description")))
        created += 1
    db.commit()
    return {"created": created, "topics": topic_list(db, student.id)}


@app.get("/api/topics")
def topics(db: Session = Depends(get_db), student: models.Student = Depends(get_current_student)):
    return topic_list(db, student.id)


def topic_list(db: Session, student_id: int):
    rows = db.query(models.Topic).filter(models.Topic.student_id == student_id).order_by(models.Topic.id).all()
    return [{"id": r.id, "name": r.name, "unit": r.unit, "subtopic": r.subtopic, "description": r.description, "exam_weight": r.exam_weight, "question_count": r.question_count} for r in rows]


@app.put("/api/topics/{topic_id}")
def update_topic(topic_id: int, payload: TopicUpdate, db: Session = Depends(get_db), student: models.Student = Depends(get_current_student)):
    topic = db.query(models.Topic).filter(models.Topic.id == topic_id, models.Topic.student_id == student.id).first()
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(topic, field, value)
    db.commit()
    db.refresh(topic)
    return topic_list(db, student.id)


@app.delete("/api/topics/{topic_id}")
def delete_topic(topic_id: int, db: Session = Depends(get_db), student: models.Student = Depends(get_current_student)):
    topic = db.query(models.Topic).filter(models.Topic.id == topic_id, models.Topic.student_id == student.id).first()
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found")
    db.delete(topic)
    db.commit()
    return {"message": "Topic deleted"}


@app.post("/api/past-papers/analyze")
def analyze_past_papers(db: Session = Depends(get_db), student: models.Student = Depends(get_current_student)):
    papers = db.query(models.Document).filter(models.Document.student_id == student.id, models.Document.document_type == "past_paper").all()
    if not papers:
        return {"questions": [], "weights": [], "message": "No past papers uploaded. Exam weight is unavailable."}

    hits = retrieve(student.id, "questions marks weight topic", document_type="past_paper", limit=20)
    if not hits:
        raise HTTPException(status_code=400, detail="No readable text was found in past papers")
    topic_names = [topic.name for topic in db.query(models.Topic).filter(models.Topic.student_id == student.id).all()]
    source = "\n".join([f"Source: {h['filename']} page {h['page_number']}\n{h['text']}" for h in hits])
    prompt = f"""Extract questions and any explicitly written marks/weight from the past-paper text. Map each question only to one of these syllabus topics: {json.dumps(topic_names)}. Return JSON {{\"questions\":[{{\"question\":\"...\",\"topic\":\"exact topic name or null\",\"marks\":null_or_number,\"page\":null_or_number}}]}}. Do not fabricate marks or topics.\n\n{source}"""
    result = generate_json(prompt)
    if not result:
        raise HTTPException(status_code=503, detail="AI past-paper analysis is unavailable. Configure GEMINI_API_KEY and try again.")

    topic_map = {topic.name.lower(): topic for topic in db.query(models.Topic).filter(models.Topic.student_id == student.id).all()}
    created = []
    for item in result.get("questions", []):
        text = str(item.get("question", "")).strip()
        if not text:
            continue
        topic = topic_map.get(str(item.get("topic", "")).lower())
        paper = papers[0]
        row = models.PastPaperQuestion(student_id=student.id, document_id=paper.id, topic_id=topic.id if topic else None, question_text=text, marks=item.get("marks"), source_page=item.get("page") if isinstance(item.get("page"), int) else None)
        db.add(row)
        db.flush()
        created.append({"id": row.id, "question_text": text, "topic_id": topic.id if topic else None, "topic_name": topic.name if topic else None, "marks": item.get("marks"), "source_page": row.source_page})

    db.commit()
    rows = db.query(models.PastPaperQuestion).filter(models.PastPaperQuestion.student_id == student.id).all()
    counts = Counter(row.topic_id for row in rows if row.topic_id)
    marked = {}
    for row in rows:
        if row.topic_id:
            marked[row.topic_id] = marked.get(row.topic_id, 0.0) + (float(row.marks) if row.marks is not None else 1.0)
    total = sum(marked.values())
    weights = []
    for topic in db.query(models.Topic).filter(models.Topic.student_id == student.id).all():
        if total:
            topic.exam_weight = round(marked.get(topic.id, 0.0) * 100.0 / total, 1)
        else:
            topic.exam_weight = None
        topic.question_count = counts.get(topic.id, 0)
        weights.append({"topic_id": topic.id, "topic_name": topic.name, "weight": topic.exam_weight, "question_count": topic.question_count})
    db.commit()
    return {"questions": created, "weights": weights, "note": "Estimated from uploaded past papers, not a guarantee of future exam patterns.", "duplicate_analysis": False}


@app.get("/api/past-papers/questions")
def past_paper_questions(db: Session = Depends(get_db), student: models.Student = Depends(get_current_student)):
    rows = db.query(models.PastPaperQuestion).filter(models.PastPaperQuestion.student_id == student.id).all()
    topic_names = {topic.id: topic.name for topic in db.query(models.Topic).filter(models.Topic.student_id == student.id).all()}
    return [{"id": r.id, "question_text": r.question_text, "topic_id": r.topic_id, "topic_name": topic_names.get(r.topic_id), "marks": r.marks, "source_page": r.source_page} for r in rows]


@app.put("/api/past-papers/questions/{question_id}")
def map_past_question(question_id: int, payload: PastPaperMappingUpdate, db: Session = Depends(get_db), student: models.Student = Depends(get_current_student)):
    row = db.query(models.PastPaperQuestion).filter(models.PastPaperQuestion.id == question_id, models.PastPaperQuestion.student_id == student.id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Question not found")
    topic = db.query(models.Topic).filter(models.Topic.id == payload.topic_id, models.Topic.student_id == student.id).first()
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found")
    row.topic_id = topic.id
    db.commit()
    return {"message": "Mapping updated"}


@app.post("/api/quiz/generate")
def generate_quiz(payload: dict, db: Session = Depends(get_db), student: models.Student = Depends(get_current_student)):
    topic_id = int(payload.get("topic_id", 0))
    count = max(1, min(int(payload.get("count", 5)), 10))
    difficulty = str(payload.get("difficulty", "medium"))
    topic = db.query(models.Topic).filter(models.Topic.id == topic_id, models.Topic.student_id == student.id).first()
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found")

    hits = retrieve(student.id, f"{topic.name} {topic.description or ''}", limit=8)
    if not hits:
        raise HTTPException(status_code=400, detail=f"Insufficient study material found for {topic.name}. Upload a relevant study document or textbook.")

    source = "\n".join([f"Source: {h['filename']} page {h['page_number']}\n{h['text']}" for h in hits])
    prompt = f"""Create {count} understanding-based {difficulty} questions about {topic.name}. Use only this uploaded material. Return JSON {{\"questions\":[{{\"question_text\":\"...\",\"question_type\":\"multiple_choice\",\"options\":[\"...\"],\"correct_answer\":\"exact option text\",\"explanation\":\"...\"}}]}}. Include a mix of multiple_choice and short_answer. Do not cite sources outside the material.\n\n{source}"""
    result = generate_json(prompt)
    if not result:
        raise HTTPException(status_code=503, detail="AI quiz generation is unavailable. Configure GEMINI_API_KEY and try again.")

    stored = []
    source_citations = citations(hits)
    for item in result.get("questions", [])[:count]:
        question_text = str(item.get("question_text", "")).strip()
        if not question_text:
            continue
        question_type = "short_answer" if item.get("question_type") == "short_answer" else "multiple_choice"
        options = item.get("options", []) if question_type == "multiple_choice" else []
        correct_answer = str(item.get("correct_answer", "")).strip()
        row = models.QuizQuestion(student_id=student.id, topic_id=topic.id, question_text=question_text, question_type=question_type, options=json.dumps(options), correct_answer=correct_answer, explanation=item.get("explanation", ""), citations=json.dumps(source_citations))
        db.add(row)
        db.flush()
        stored.append({"id": row.id, "question_text": question_text, "question_type": question_type, "options": options, "difficulty": difficulty, "citations": source_citations})
    db.commit()
    if not stored:
        raise HTTPException(status_code=502, detail="The AI returned no usable questions")
    return {"topic_id": topic.id, "topic_name": topic.name, "questions": stored}


@app.post("/api/quiz/submit")
def submit_quiz(payload: SubmitRequest, db: Session = Depends(get_db), student: models.Student = Depends(get_current_student)):
    topic = db.query(models.Topic).filter(models.Topic.id == payload.topic_id, models.Topic.student_id == student.id).first()
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found")
    if not payload.answers:
        raise HTTPException(status_code=400, detail="At least one answer is required")

    attempt = models.QuizAttempt(student_id=student.id, topic_id=topic.id, difficulty=payload.difficulty, question_count=len(payload.answers))
    db.add(attempt)
    db.flush()
    total = 0.0
    results = []
    for submitted in payload.answers:
        question = db.query(models.QuizQuestion).filter(models.QuizQuestion.id == submitted.question_id, models.QuizQuestion.student_id == student.id).first()
        if not question:
            continue
        question.attempt_id = attempt.id
        is_correct = False
        score = 0.0
        explanation = question.explanation or ""
        missed = ""

        if question.question_type == "multiple_choice":
            is_correct = submitted.answer.strip().lower() == question.correct_answer.strip().lower()
            score = 1.0 if is_correct else 0.0
        else:
            hits = retrieve(student.id, f"{question.question_text} {submitted.answer}", topic=topic.name, limit=4)
            source = "\n".join([f"Source: {h['filename']} page {h['page_number']}\n{h['text']}" for h in hits])
            prompt = f"""Evaluate a student's short answer against the expected answer and uploaded source. Accept different wording if the key concepts are present. Return JSON {{\"is_correct\":true_or_false,\"score\":0_to_1,\"explanation\":\"...\",\"missed_concepts\":\"...\"}}.\nQuestion: {question.question_text}\nExpected: {question.correct_answer}\nStudent: {submitted.answer}\nSource:\n{source or 'No supporting source retrieved'}"""
            evaluation = generate_json(prompt) if source else None
            if evaluation:
                is_correct = bool(evaluation.get("is_correct"))
                score = max(0.0, min(1.0, float(evaluation.get("score", 0))))
                explanation = evaluation.get("explanation", explanation)
                missed = evaluation.get("missed_concepts", "")
            else:
                explanation = "AI evaluation requires GEMINI_API_KEY and sufficient retrieved source material."

        total += score
        db.add(models.QuizAnswer(attempt_id=attempt.id, question_id=question.id, student_answer=submitted.answer, is_correct=is_correct, score=score, explanation=explanation, missed_concepts=missed))
        results.append({"question_id": question.id, "is_correct": is_correct, "score": round(score * 100, 1), "explanation": explanation, "missed_concepts": missed, "expected_answer": question.correct_answer, "citations": json.loads(question.citations or "[]")})

    denominator = len(results) or 1
    attempt.score = round(total * 100.0 / denominator, 1)
    db.commit()
    db.refresh(attempt)
    return {"attempt_id": attempt.id, "topic_id": topic.id, "topic_name": topic.name, "score": attempt.score, "results": results}


@app.get("/api/quiz/history")
def quiz_history(db: Session = Depends(get_db), student: models.Student = Depends(get_current_student)):
    attempts = db.query(models.QuizAttempt).filter(models.QuizAttempt.student_id == student.id).order_by(models.QuizAttempt.created_at.desc()).all()
    names = {topic.id: topic.name for topic in db.query(models.Topic).filter(models.Topic.student_id == student.id).all()}
    return [{"id": r.id, "topic_id": r.topic_id, "topic_name": names.get(r.topic_id), "score": r.score, "question_count": r.question_count, "difficulty": r.difficulty, "created_at": r.created_at.isoformat() if r.created_at else None} for r in attempts]


def gap_items(db: Session, student: models.Student):
    items = []
    for topic in db.query(models.Topic).filter(models.Topic.student_id == student.id).all():
        attempts = db.query(models.QuizAttempt).filter(models.QuizAttempt.student_id == student.id, models.QuizAttempt.topic_id == topic.id).all()
        if not attempts:
            status_name = "Not Assessed"
            score = None
            reason = "No quiz assessment is available for this topic yet."
            action = "Take a diagnostic quiz for this topic."
        else:
            score = round(sum(a.score for a in attempts) / len(attempts), 1)
            if score < 50:
                status_name = "Weak"
                reason = f"Average quiz score is {score:.1f}%, below 50%."
                action = "Review the source material and retry a diagnostic quiz."
            elif score < 80:
                status_name = "Medium"
                reason = f"Average quiz score is {score:.1f}%, between 50% and 79.9%."
                action = "Practice recall and revisit missed concepts."
            else:
                status_name = "Strong"
                reason = f"Average quiz score is {score:.1f}%, at or above 80%."
                action = "Use spaced review to retain the topic."
        items.append({"topic_id": topic.id, "topic_name": topic.name, "score": score, "attempt_count": len(attempts), "status": status_name, "exam_weight": topic.exam_weight, "reason": reason, "recommended_action": action})
    return items


@app.get("/api/gaps")
def gaps(db: Session = Depends(get_db), student: models.Student = Depends(get_current_student)):
    return {"topics": gap_items(db, student)}


@app.post("/api/revision/generate")
def generate_revision(payload: RevisionRequest, db: Session = Depends(get_db), student: models.Student = Depends(get_current_student)):
    items = gap_items(db, student)
    if not items:
        return {"tasks": [], "message": "Add syllabus topics before generating a revision plan."}

    def rank(item):
        status = item["status"]
        weight = item["exam_weight"] if item["exam_weight"] is not None else -1
        score = item["score"] if item["score"] is not None else 100
        status_rank = {"Weak": 0, "Medium": 1, "Strong": 2, "Not Assessed": 1}.get(status, 3)
        return (status_rank, -weight, score)

    items.sort(key=rank)
    days = max(1, min(payload.days_until_exam, 30))
    minutes_per_day = max(15, min(int(payload.hours_per_day * 60), 480))
    db.query(models.RevisionTask).filter(models.RevisionTask.student_id == student.id).delete()
    tasks = []
    for index, item in enumerate(items):
        day = (index % days) + 1
        topic = db.query(models.Topic).filter(models.Topic.id == item["topic_id"], models.Topic.student_id == student.id).first()
        if item["status"] == "Weak":
            priority = "High"
            activity = "Review source notes, correct missed concepts, then complete a 5-question quiz."
        elif item["status"] == "Medium":
            priority = "Medium"
            activity = "Use active recall: summarize the topic, solve practice questions, and recheck weak points."
        elif item["status"] == "Strong":
            priority = "Low"
            activity = "Use spaced recall: summarize key points and answer two mixed practice questions."
        else:
            priority = "Medium"
            activity = "Complete a diagnostic quiz, then review the uploaded material for missed concepts."
        estimated = min(60, max(20, minutes_per_day // max(1, min(4, len(items)))))
        reason = item["reason"]
        if item["exam_weight"] is not None:
            reason += f" Estimated exam weight: {item['exam_weight']}%."
        row = models.RevisionTask(student_id=student.id, day=day, topic_id=item["topic_id"], priority=priority, estimated_minutes=estimated, activity=activity, reason=reason)
        db.add(row)
        db.flush()
        tasks.append({"id": row.id, "day": day, "topic_id": item["topic_id"], "topic_name": topic.name if topic else "", "priority": priority, "estimated_minutes": estimated, "activity": activity, "reason": reason})
    db.commit()
    return {"tasks": tasks, "days": days, "minutes_per_day": minutes_per_day}


@app.get("/api/revision")
def get_revision(db: Session = Depends(get_db), student: models.Student = Depends(get_current_student)):
    rows = db.query(models.RevisionTask).filter(models.RevisionTask.student_id == student.id).order_by(models.RevisionTask.day, models.RevisionTask.id).all()
    names = {topic.id: topic.name for topic in db.query(models.Topic).filter(models.Topic.student_id == student.id).all()}
    return [{"id": r.id, "day": r.day, "topic_id": r.topic_id, "topic_name": names.get(r.topic_id), "priority": r.priority, "estimated_minutes": r.estimated_minutes, "activity": r.activity, "reason": r.reason} for r in rows]


class ChatRequest(BaseModel):
    topic_id: int | None = None
    message: str


@app.post("/api/chat")
def chat(payload: ChatRequest, db: Session = Depends(get_db), student: models.Student = Depends(get_current_student)):
    if not payload.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    topic = db.query(models.Topic).filter(models.Topic.id == payload.topic_id, models.Topic.student_id == student.id).first() if payload.topic_id else None
    query = f"{topic.name}: {payload.message}" if topic else payload.message
    hits = retrieve(student.id, query, topic=topic.name if topic else None, limit=6)
    if not hits:
        answer = missing_context_message()
        source_citations = []
    else:
        source = "\n".join([f"Source: {h['filename']} page {h['page_number']}\n{h['text']}" for h in hits])
        prompt = f"""Answer the student's question using only the uploaded material below. Explain simply and do not invent facts. If the material is insufficient, say exactly: {missing_context_message()}\n\nMaterial:\n{source}\n\nQuestion: {payload.message}"""
        answer = generate_text(prompt) or missing_context_message()
        source_citations = citations(hits)

    db.add(models.ChatMessage(student_id=student.id, topic_id=topic.id if topic else None, role="user", content=payload.message))
    db.add(models.ChatMessage(student_id=student.id, topic_id=topic.id if topic else None, role="assistant", content=answer, citations=json.dumps(source_citations)))
    db.commit()
    return {"answer": answer, "citations": source_citations}


@app.get("/api/chat/history")
def chat_history(topic_id: int | None = None, db: Session = Depends(get_db), student: models.Student = Depends(get_current_student)):
    query = db.query(models.ChatMessage).filter(models.ChatMessage.student_id == student.id)
    if topic_id:
        query = query.filter(models.ChatMessage.topic_id == topic_id)
    rows = query.order_by(models.ChatMessage.created_at.asc()).all()
    return [{"id": r.id, "role": r.role, "content": r.content, "citations": json.loads(r.citations or "[]"), "created_at": r.created_at.isoformat() if r.created_at else None} for r in rows]


@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db), student: models.Student = Depends(get_current_student)):
    gaps = gap_items(db, student)
    attempts = db.query(models.QuizAttempt).filter(models.QuizAttempt.student_id == student.id).order_by(models.QuizAttempt.created_at.desc()).all()
    names = {topic.id: topic.name for topic in db.query(models.Topic).filter(models.Topic.student_id == student.id).all()}
    assessed = sum(1 for item in gaps if item["status"] != "Not Assessed")
    scores = [attempt.score for attempt in attempts]
    status_counts = {status_name: sum(1 for item in gaps if item["status"] == status_name) for status_name in ["Weak", "Medium", "Strong", "Not Assessed"]}
    revision = get_revision(db, student)
    documents = db.query(models.Document).filter(models.Document.student_id == student.id).count()
    return {
        "student": {"name": student.name, "email": student.email},
        "total_topics": len(gaps), "topics_assessed": assessed,
        "weak_topics": status_counts["Weak"], "medium_topics": status_counts["Medium"], "strong_topics": status_counts["Strong"],
        "overall_progress": round(sum(scores) / len(scores), 1) if scores else 0,
        "average_score": round(sum(scores) / len(scores), 1) if scores else 0,
        "document_count": documents,
        "gaps": gaps,
        "recent_attempts": [{"id": r.id, "topic_name": names.get(r.topic_id), "score": r.score, "created_at": r.created_at.isoformat() if r.created_at else None} for r in attempts[:5]],
        "revision_summary": revision[:8],
        "ai": ai_status(),
    }