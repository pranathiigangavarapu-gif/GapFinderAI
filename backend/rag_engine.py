import hashlib
import json
import os
import re
from pathlib import Path

import chromadb
import numpy as np
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).resolve().with_name(".env"))

API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

_chroma = chromadb.PersistentClient(path="./chroma_db")
collection = _chroma.get_or_create_collection("gapfinder_chunks")


class GeminiRequestError(RuntimeError):
    pass


def embedding(text: str):
    vector = np.zeros(384, dtype=np.float32)
    for token in re.findall(r"[a-z0-9]+", text.lower(), re.UNICODE):
        index = int(hashlib.sha1(token.encode()).hexdigest()[:8], 16) % 384
        vector[index] += 1.0
    norm = np.linalg.norm(vector)
    return (vector / norm).tolist() if norm else vector.tolist()


def index_chunk(chunk_id: str, text: str, metadata: dict):
    collection.upsert(ids=[chunk_id], embeddings=[embedding(text)], documents=[text], metadatas=[metadata])


def retrieve(student_id: int, query: str, document_type: str = None, topic: str = None, limit: int = 6):
    where = {"student_id": str(student_id)}
    if document_type:
        where = {"$and": [where, {"document_type": document_type}]}
    if topic:
        # Topic metadata is assigned lazily; student-scoped query text is the reliable ranking signal.
        pass

    try:
        result = collection.query(
            query_embeddings=[embedding(query)],
            n_results=min(limit, max(collection.count(), 1)),
            where=where,
            include=["documents", "metadatas", "distances"],
        )
    except Exception:
        return []

    hits = []
    documents = result.get("documents", [[]])[0]
    metadatas = result.get("metadatas", [[]])[0]
    distances = result.get("distances", [[]])[0]
    for text, metadata, distance in zip(documents, metadatas, distances):
        hits.append({
            "text": text,
            "filename": metadata.get("filename", "Unknown source"),
            "page_number": metadata.get("page_number"),
            "document_type": metadata.get("document_type", ""),
            "distance": distance,
        })
    return hits


def citations(hits):
    return [
        {
            "filename": hit["filename"],
            "page_number": hit["page_number"],
            "excerpt": hit["text"][:700],
        }
        for hit in hits
    ]


def ai_status():
    if not API_KEY:
        return {
            "configured": False,
            "model": None,
            "message": "Gemini API key is missing. Set GEMINI_API_KEY in backend/.env to enable AI features.",
        }
    try:
        from google import genai
    except ImportError:
        return {
            "configured": True,
            "model": MODEL,
            "message": "GEMINI_API_KEY is set, but the Google GenAI SDK is unavailable. Install backend requirements.",
        }
    return {
        "configured": True,
        "model": MODEL,
        "message": "Gemini API key is configured.",
    }


def missing_context_message():
    return "I couldn't find sufficient information in your uploaded study materials to answer this confidently."


def _generate_content(prompt: str):
    if not API_KEY:
        return None
    try:
        from google import genai
        client = genai.Client(api_key=API_KEY)
    except ImportError:
        raise GeminiRequestError("Google GenAI SDK is unavailable. Install backend requirements.") from None
    except Exception as exc:
        raise GeminiRequestError(f"Gemini client initialization failed ({type(exc).__name__}).") from None

    try:
        return client.models.generate_content(model=MODEL, contents=prompt)
    except Exception as exc:
        raise GeminiRequestError(f"Gemini request failed ({type(exc).__name__}).") from None


def generate_json(prompt: str):
    response = _generate_content(prompt)
    if response is None:
        return None
    try:
        raw = (response.text or "").strip()
        raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.I)
        raw = re.sub(r"```\s*$", "", raw)
        return json.loads(raw)
    except (AttributeError, TypeError, json.JSONDecodeError):
        raise GeminiRequestError("Gemini returned invalid JSON.") from None


def generate_text(prompt: str):
    response = _generate_content(prompt)
    if response is None:
        return None
    try:
        return (response.text or "").strip()
    except AttributeError:
        raise GeminiRequestError("Gemini returned an invalid text response.") from None
