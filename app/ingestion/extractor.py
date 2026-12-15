"""Grounded input extraction from raw text, digital PDFs (PyMuPDF), and images (RapidOCR)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

_OCR_ENGINE = None


@dataclass
class ExtractedInput:
    """Normalized textbook/topic context extracted for grounded LLM planning."""

    source_kind: str  # "text", "pdf", "image", "mixed"
    text: str
    char_count: int
    page_count: int = 1
    warnings: tuple[str, ...] = ()


def _get_rapidocr():
    """Lazy-initialize RapidOCR ONNX engine so app startup stays instant."""
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        from rapidocr_onnxruntime import RapidOCR

        _OCR_ENGINE = RapidOCR()
    return _OCR_ENGINE


def extract_text_from_pdf(pdf_bytes: bytes, max_pages: int = 6) -> tuple[str, int, list[str]]:
    """Extract readable text from PDF pages, falling back to OCR on scanned pages."""
    import pymupdf

    warnings: list[str] = []
    chunks: list[str] = []
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    total_pages = len(doc)
    limit = min(total_pages, max_pages)
    if total_pages > max_pages:
        warnings.append(f"PDF has {total_pages} pages; processed first {max_pages} pages for fast lesson focus.")

    for page_idx in range(limit):
        page = doc[page_idx]
        text = page.get_text("text").strip()
        if len(text) >= 40:
            chunks.append(f"[Page {page_idx + 1}]\n{text}")
        else:
            # Scanned PDF page fallback via offline RapidOCR
            pix = page.get_pixmap(dpi=180)
            ocr_text = extract_text_from_image(pix.tobytes("png"))
            if ocr_text.strip():
                chunks.append(f"[Page {page_idx + 1} OCR]\n{ocr_text}")

    doc.close()
    return "\n\n".join(chunks).strip(), total_pages, warnings


def extract_text_from_image(image_bytes: bytes) -> str:
    """Run 100% offline RapidOCR on textbook/board images."""
    import io
    import numpy as np
    from PIL import Image

    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    ocr = _get_rapidocr()
    result, _ = ocr(np.array(img))
    if not result:
        return ""
    lines = [entry[1].strip() for entry in result if len(entry) >= 2 and entry[1]]
    return "\n".join(lines).strip()


def merge_grounded_inputs(
    topic_prompt: str = "",
    filename: Optional[str] = None,
    file_bytes: Optional[bytes] = None,
    max_chars: int = 8000,
) -> ExtractedInput:
    """Combine user prompt and optional PDF/image upload into bounded grounded context."""
    parts: list[str] = []
    warnings: list[str] = []
    page_count = 1
    kind = "text"

    cleaned_prompt = (topic_prompt or "").strip()
    if cleaned_prompt:
        parts.append(f"User Topic / Prompt:\n{cleaned_prompt}")

    if file_bytes and filename:
        ext = Path(filename).suffix.lower()
        if ext == ".pdf":
            pdf_text, page_count, pdf_warns = extract_text_from_pdf(file_bytes)
            warnings.extend(pdf_warns)
            if pdf_text:
                parts.append(f"Uploaded Textbook PDF ({filename}):\n{pdf_text}")
                kind = "mixed" if cleaned_prompt else "pdf"
            else:
                warnings.append("No readable text or OCR content found inside the uploaded PDF.")
        elif ext in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
            img_text = extract_text_from_image(file_bytes)
            if img_text:
                parts.append(f"Uploaded Image OCR ({filename}):\n{img_text}")
                kind = "mixed" if cleaned_prompt else "image"
            else:
                warnings.append("RapidOCR found no legible text in the uploaded image.")
        elif ext in {".txt", ".md"}:
            raw_txt = file_bytes.decode("utf-8", errors="replace").strip()
            if raw_txt:
                parts.append(f"Uploaded Notes ({filename}):\n{raw_txt}")
                kind = "mixed" if cleaned_prompt else "text"
        else:
            warnings.append(f"Unsupported attachment extension '{ext}'; ignored.")

    combined = "\n\n".join(parts).strip()
    if len(combined) > max_chars:
        combined = combined[:max_chars] + "\n...[truncated to fit local 3B context window]"
        warnings.append(f"Input truncated to {max_chars} chars for fast local inference.")

    return ExtractedInput(
        source_kind=kind,
        text=combined,
        char_count=len(combined),
        page_count=page_count,
        warnings=tuple(warnings),
    )
