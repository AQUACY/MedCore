from __future__ import annotations

import shutil
from io import BytesIO
from pathlib import Path

from app.modules.retrieval.services.extract import Extracted, ExtractedTable
from app.modules.retrieval.services.magic import MIME_JPEG, MIME_PDF, MIME_PNG, MIME_TIFF

_CANDIDATES = (
    "tesseract",
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
)


def tesseract_cmd() -> str | None:
    for candidate in _CANDIDATES:
        if "\\" in candidate or "/" in candidate:
            if Path(candidate).exists():
                return candidate
        else:
            found = shutil.which(candidate)
            if found:
                return found
    return None


def available() -> bool:
    return tesseract_cmd() is not None


def run_ocr(data: bytes | None, mime: str | None) -> Extracted | None:
    if not data or not mime or not available():
        return None
    try:
        import pytesseract
        from PIL import Image
    except ImportError:
        return None
    cmd = tesseract_cmd()
    if cmd:
        pytesseract.pytesseract.tesseract_cmd = cmd
    if mime == MIME_PDF:
        return _ocr_pdf(data, pytesseract)
    if mime in {MIME_PNG, MIME_JPEG, MIME_TIFF}:
        image = Image.open(BytesIO(data))
        text = pytesseract.image_to_string(image) or ""
        return Extracted(text=text.strip(), page_count=1, ocr_needed=False)
    return None


def _ocr_pdf(data: bytes, pytesseract) -> Extracted | None:
    import fitz

    doc = fitz.open(stream=data, filetype="pdf")
    pages: list[str] = []
    tables: list[ExtractedTable] = []
    matrix = fitz.Matrix(2.0, 2.0)
    for i, page in enumerate(doc, start=1):
        pix = page.get_pixmap(matrix=matrix, alpha=False)
        png = pix.tobytes("png")
        from PIL import Image

        image = Image.open(BytesIO(png))
        text = (pytesseract.image_to_string(image) or "").strip()
        if text:
            pages.append(f"## Page {i}\n{text}")
    text = "\n\n".join(pages).strip()
    if not text:
        return Extracted(text="", page_count=doc.page_count, tables=tables, ocr_needed=True)
    return Extracted(text=text, page_count=doc.page_count, tables=tables, ocr_needed=False)
