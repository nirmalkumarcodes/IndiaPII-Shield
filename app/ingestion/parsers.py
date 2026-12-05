from __future__ import annotations

import csv
import io
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader


def parse_txt(data: bytes) -> str:
    """Decode plain UTF-8 text."""
    return data.decode("utf-8", errors="replace")


def parse_csv(data: bytes) -> str:
    """Parse CSV rows into newline-separated text lines."""
    text = data.decode("utf-8", errors="replace")
    reader = csv.reader(io.StringIO(text))
    return "\n".join(" | ".join(cell.strip() for cell in row) for row in reader if row)


def parse_pdf(data: bytes) -> str:
    """Extract text from all pages of a PDF document."""
    reader = PdfReader(io.BytesIO(data))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(p for p in pages if p.strip())


def parse_docx(data: bytes) -> str:
    """Extract paragraph text from a DOCX document."""
    doc = DocxDocument(io.BytesIO(data))
    return "\n".join(p.text for p in doc.paragraphs if p.text.strip())


def parse_document(filename: str, data: bytes) -> str:
    """Dispatch document parsing by file extension."""
    ext = Path(filename).suffix.lower()
    if ext in (".txt", ".md", ""):
        return parse_txt(data)
    if ext == ".csv":
        return parse_csv(data)
    if ext == ".pdf":
        return parse_pdf(data)
    if ext == ".docx":
        return parse_docx(data)
    raise ValueError(f"Unsupported document extension: {ext}")
