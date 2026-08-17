from __future__ import annotations

import re
from dataclasses import dataclass, field
from io import BytesIO

NOISE_LINE = re.compile(
    r"^(camscanner|scanned by camscanner|scanned with camscanner|scan\s+\d+|page\s+\d+(\s+of\s+\d+)?|--?\s*\d+\s+of\s+\d+\s*--?)$",
    re.IGNORECASE,
)

from app.modules.retrieval.services.magic import (
    MIME_CSV,
    MIME_DOCX,
    MIME_JPEG,
    MIME_MD,
    MIME_PDF,
    MIME_PNG,
    MIME_PPTX,
    MIME_TIFF,
    MIME_TXT,
    MIME_XLSX,
)


@dataclass
class ExtractedTable:
    page: int | None
    section: str | None
    rows: list[list[str]]

    def linearised(self) -> str:
        lines = []
        header = self.rows[0] if self.rows else []
        for row in self.rows[1:] or self.rows:
            parts = []
            for i, cell in enumerate(row):
                label = header[i] if i < len(header) else f"col{i+1}"
                parts.append(f"{label}: {cell}")
            lines.append("; ".join(parts))
        return "\n".join(lines)


@dataclass
class Extracted:
    text: str
    page_count: int | None = None
    tables: list[ExtractedTable] = field(default_factory=list)
    ocr_needed: bool = False


def extract(data: bytes | None, mime: str | None, markdown_body: str | None = None) -> Extracted:
    if markdown_body and (not data or mime in {MIME_MD, MIME_TXT, None}):
        return Extracted(text=markdown_body.strip(), page_count=None)
    if not data or not mime:
        return Extracted(text=(markdown_body or "").strip(), ocr_needed=not (markdown_body or "").strip())
    if mime == MIME_PDF:
        return _pdf(data)
    if mime == MIME_DOCX:
        return _docx(data)
    if mime == MIME_PPTX:
        return _pptx(data)
    if mime == MIME_XLSX:
        return _xlsx(data)
    if mime in {MIME_MD, MIME_TXT, MIME_CSV}:
        text = data.decode("utf-8", errors="replace").strip()
        return Extracted(text=text)
    if mime in {MIME_PNG, MIME_JPEG, MIME_TIFF}:
        return Extracted(text="", ocr_needed=True)
    return Extracted(text="", ocr_needed=False)


def _pdf(data: bytes) -> Extracted:
    import fitz

    doc = fitz.open(stream=data, filetype="pdf")
    pages: list[str] = []
    tables: list[ExtractedTable] = []
    for i, page in enumerate(doc, start=1):
        pages.append(page.get_text("text") or "")
        finder = getattr(page, "find_tables", None)
        if not finder:
            continue
        try:
            found = finder()
        except Exception:
            continue
        tables_iter = getattr(found, "tables", found) or []
        for table in tables_iter:
            rows = [[str(c or "").strip() for c in row] for row in (table.extract() or [])]
            if rows:
                tables.append(ExtractedTable(page=i, section=None, rows=rows))
    text = "\n\n".join(p.strip() for p in pages if p.strip())
    clean = substantive_text(text)
    ocr_needed = len(clean) < max(40, 20 * max(len(pages), 1))
    return Extracted(text=clean, page_count=doc.page_count, tables=tables, ocr_needed=ocr_needed)


def substantive_text(text: str | None) -> str:
    if not text:
        return ""
    kept = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or NOISE_LINE.match(line):
            continue
        kept.append(line)
    return "\n".join(kept).strip()


def is_scanner_junk(text: str | None) -> bool:
    if not (text or "").strip():
        return True
    return not substantive_text(text)


def _docx(data: bytes) -> Extracted:
    from docx import Document as Docx

    document = Docx(BytesIO(data))
    parts: list[str] = []
    tables: list[ExtractedTable] = []
    for para in document.paragraphs:
        style = (para.style.name if para.style else "") or ""
        text = para.text.strip()
        if not text:
            continue
        if style.startswith("Heading"):
            level = "".join(ch for ch in style if ch.isdigit()) or "1"
            parts.append(f"{'#' * int(level)} {text}")
        elif style == "Title":
            parts.append(f"# {text}")
        elif style == "Subtitle":
            parts.append(f"## {text}")
        else:
            parts.append(text)
    for table in document.tables:
        rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
        if rows:
            tables.append(ExtractedTable(page=None, section=None, rows=rows))
    text = "\n\n".join(parts)
    return Extracted(text=text, tables=tables, ocr_needed=not text.strip())


def _pptx(data: bytes) -> Extracted:
    try:
        from pptx import Presentation
        pres = Presentation(BytesIO(data))
        slides: list[str] = []
        for i, slide in enumerate(pres.slides, start=1):
            bits = []
            for shape in slide.shapes:
                if getattr(shape, "has_text_frame", False):
                    t = shape.text_frame.text.strip()
                    if t:
                        bits.append(t)
                if getattr(shape, "has_table", False):
                    for row in shape.table.rows:
                        cells = [cell.text.strip() for cell in row.cells]
                        if any(cells):
                            bits.append(" | ".join(cells))
            if bits:
                slides.append(f"## Slide {i}\n" + "\n".join(bits))
        text = "\n\n".join(slides)
        return Extracted(text=text, page_count=len(pres.slides), ocr_needed=False)
    except Exception:
        return Extracted(text="", ocr_needed=False)


def _xlsx(data: bytes) -> Extracted:
    try:
        from openpyxl import load_workbook
        wb = load_workbook(BytesIO(data), read_only=True, data_only=True)
        tables: list[ExtractedTable] = []
        parts: list[str] = []
        for sheet in wb.worksheets:
            rows = []
            for row in sheet.iter_rows(values_only=True):
                cells = ["" if c is None else str(c).strip() for c in row]
                if any(cells):
                    rows.append(cells)
            if not rows:
                continue
            tables.append(ExtractedTable(page=None, section=sheet.title, rows=rows[:200]))
            preview = "\n".join(" | ".join(r) for r in rows[:80])
            parts.append(f"## {sheet.title}\n{preview}")
        wb.close()
        return Extracted(text="\n\n".join(parts), tables=tables, ocr_needed=False)
    except Exception:
        return Extracted(text="", ocr_needed=False)
