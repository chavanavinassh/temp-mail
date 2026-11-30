"""
Safe, dependency-free attachment text extraction for Searchable Attachment Text Index
(Plus Family+) and Pro Developer `POST /attachments/{id}/text`.
"""
from __future__ import annotations

import re
import zlib


def extract_attachment_text(raw_bytes: bytes, content_type: str | None, filename: str | None = None) -> str | None:
    """
    Extract safe plain text from text/*, JSON, CSV, or PDF attachments.
    Caps output at 32 KB to protect database storage.
    """
    if not raw_bytes:
        return None
    ct = (content_type or "").lower()
    fname = (filename or "").lower()

    if ct.startswith("text/") or ct in ("application/json", "application/xml", "application/csv") or fname.endswith(
        (".txt", ".csv", ".json", ".log", ".md", ".xml")
    ):
        text = raw_bytes.decode("utf-8", errors="replace").strip()
        return text[:32768] if text else None

    if ct == "application/pdf" or fname.endswith(".pdf"):
        return _extract_pdf_text(raw_bytes)

    return None


def _extract_pdf_text(pdf_bytes: bytes) -> str | None:
    """
    Extract readable ASCII/UTF-8 text runs and decompressed FlateDecode streams from PDFs
    without native C dependencies or executing any PDF JS.
    """
    chunks: list[str] = []

    # 1. Inspect raw literal parenthesized PDF text strings: (Hello) Tj
    raw_latin = pdf_bytes.decode("latin-1", errors="ignore")
    for m in re.finditer(r"\(([^()\\]{3,300})\)", raw_latin):
        cleaned = re.sub(r"[^\x20-\x7e\n]", " ", m.group(1)).strip()
        if len(cleaned) >= 3 and any(ch.isalpha() for ch in cleaned):
            chunks.append(cleaned)

    # 2. Attempt FlateDecode stream decompression and extract Tj strings
    for stream_m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", pdf_bytes, re.S):
        try:
            decompressed = zlib.decompress(stream_m.group(1)).decode("latin-1", errors="ignore")
            for t_m in re.finditer(r"\(([^()\\]{2,300})\)", decompressed):
                cleaned = re.sub(r"[^\x20-\x7e\n]", " ", t_m.group(1)).strip()
                if len(cleaned) >= 2 and any(ch.isalnum() for ch in cleaned):
                    chunks.append(cleaned)
        except Exception:
            continue

    combined = " ".join(dict.fromkeys(chunks)).strip()
    if combined:
        return combined[:32768]
    return None
