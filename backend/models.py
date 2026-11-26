from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from database import Base


class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    password = Column(String)
    created_at = Column(DateTime, server_default=func.now())

    documents = relationship("Document", back_populates="student", cascade="all, delete-orphan")
    topics = relationship("Topic", back_populates="student", cascade="all, delete-orphan")


class Topic(Base):
    __tablename__ = "topics"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    name = Column(String, nullable=False)
    unit = Column(String)
    subtopic = Column(String)
    description = Column(Text)
    exam_weight = Column(Float)
    question_count = Column(Integer, default=0)

    student = relationship("Student", back_populates="topics")


class PastPaperQuestion(Base):
    __tablename__ = "past_paper_questions"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    topic_id = Column(Integer, ForeignKey("topics.id"))
    question_text = Column(Text, nullable=False)
    marks = Column(Float)
    source_page = Column(Integer)


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    topic_id = Column(Integer, ForeignKey("topics.id"), nullable=False)
    difficulty = Column(String, default="medium")
    score = Column(Float, default=0.0)
    question_count = Column(Integer, default=0)
    created_at = Column(DateTime, server_default=func.now())


class QuizQuestion(Base):
    __tablename__ = "quiz_questions"

    id = Column(Integer, primary_key=True, index=True)
    attempt_id = Column(Integer, ForeignKey("quiz_attempts.id", ondelete="CASCADE"), nullable=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    topic_id = Column(Integer, ForeignKey("topics.id"), nullable=False)
    question_text = Column(Text, nullable=False)
    question_type = Column(String, default="multiple_choice")
    options = Column(Text)
    correct_answer = Column(Text, nullable=False)
    explanation = Column(Text)
    citations = Column(Text)


class QuizAnswer(Base):
    __tablename__ = "quiz_answers"

    id = Column(Integer, primary_key=True, index=True)
    attempt_id = Column(Integer, ForeignKey("quiz_attempts.id"), nullable=False)
    question_id = Column(Integer, ForeignKey("quiz_questions.id"), nullable=False)
    student_answer = Column(Text)
    is_correct = Column(Boolean)
    score = Column(Float, default=0.0)
    explanation = Column(Text)
    missed_concepts = Column(Text)


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    filename = Column(String, nullable=False)
    stored_name = Column(String, nullable=False)
    document_type = Column(String, nullable=False)
    file_size = Column(Integer, default=0)
    status = Column(String, default="processed")
    error_message = Column(Text)
    file_hash = Column(String, index=True)
    created_at = Column(DateTime, server_default=func.now())

    student = relationship("Student", back_populates="documents")
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    filename = Column(String, nullable=False)
    document_type = Column(String, nullable=False)
    page_number = Column(Integer)
    topic = Column(String)
    content = Column(Text, nullable=False)

    document = relationship("Document", back_populates="chunks")


class RevisionTask(Base):
    __tablename__ = "revision_tasks"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    day = Column(Integer, nullable=False)
    topic_id = Column(Integer, ForeignKey("topics.id"), nullable=False)
    priority = Column(String, nullable=False)
    estimated_minutes = Column(Integer, nullable=False)
    activity = Column(Text, nullable=False)
    reason = Column(Text)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    topic_id = Column(Integer, ForeignKey("topics.id"), nullable=True)
    role = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    citations = Column(Text)
    created_at = Column(DateTime, server_default=func.now())