import hashlib
from pathlib import Path

import fitz


UPLOAD_EXTENSIONS = {"syllabus": {".pdf"}, "study": {".pdf", ".txt"}, "past_paper": {".pdf", ".txt"}}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def extract_text(path: Path):
    pages = []
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        with fitz.open(path) as pdf:
            for index, page in enumerate(pdf, start=1):
                text = page.get_text("text").strip()
                if text:
                    pages.append((index, text))
    elif suffix == ".txt":
        text = path.read_text(encoding="utf-8", errors="replace").strip()
        if text:
            pages.append((1, text))
    return pages


def chunk_pages(pages, chunk_size=1400, overlap=200):
    chunks = []
    for page_number, text in pages:
        start = 0
        while start < len(text):
            end = min(start + chunk_size, len(text))
            chunk = text[start:end].strip()
            if chunk:
                chunks.append({"content": chunk, "page_number": page_number})
            if end == len(text):
                break
            start = end - overlap
    return chunks
