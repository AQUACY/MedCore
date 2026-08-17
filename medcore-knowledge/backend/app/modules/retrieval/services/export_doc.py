from __future__ import annotations

import re
from io import BytesIO

from docx import Document as Docx
from docx.shared import Pt


def markdown_to_docx(markdown: str, title: str | None = None) -> bytes:
    document = Docx()
    if title:
        document.add_heading(title, level=0)
    for raw in markdown.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        if line.startswith("### "):
            document.add_heading(line[4:].strip(), level=3)
        elif line.startswith("## "):
            document.add_heading(line[3:].strip(), level=2)
        elif line.startswith("# "):
            document.add_heading(line[2:].strip(), level=1)
        elif line.startswith("- "):
            document.add_paragraph(line[2:].strip(), style="List Bullet")
        elif re.match(r"^\d+\. ", line):
            document.add_paragraph(re.sub(r"^\d+\.\s+", "", line), style="List Number")
        else:
            paragraph = document.add_paragraph(_plain(line))
            for run in paragraph.runs:
                run.font.size = Pt(11)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def markdown_to_pdf(markdown: str, title: str | None = None) -> bytes:
    import fitz

    doc = fitz.open()
    page = doc.new_page()
    margin = 54
    y = margin
    max_width = page.rect.width - margin * 2

    def ensure_space(needed: float):
        nonlocal page, y
        if y + needed > page.rect.height - 54:
            page = doc.new_page()
            y = margin

    def put(text: str, size: float, bold: bool = False) -> None:
        nonlocal y
        font = "hebo" if bold else "helv"
        words = text.split()
        line = ""
        for word in words or [""]:
            trial = (line + " " + word).strip()
            width = fitz.get_text_length(trial, fontname=font, fontsize=size)
            if width > max_width and line:
                ensure_space(size + 6)
                page.insert_text((margin, y), line, fontsize=size, fontname=font)
                y += size + 5
                line = word
            else:
                line = trial
        if line:
            ensure_space(size + 6)
            page.insert_text((margin, y), line, fontsize=size, fontname=font)
            y += size + 5

    if title:
        put(title, 18, True)
        y += 6
    for raw in markdown.splitlines():
        line = raw.rstrip()
        if not line.strip():
            y += 8
            continue
        if line.startswith("# "):
            put(line[2:].strip(), 16, True)
        elif line.startswith("## "):
            put(line[3:].strip(), 13, True)
        elif line.startswith("### "):
            put(line[4:].strip(), 12, True)
        else:
            put(_plain(line), 10.5, False)
    data = doc.tobytes()
    doc.close()
    return data


def _plain(line: str) -> str:
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", line)
    text = re.sub(r"\*(.+?)\*", r"\1", text)
    return text.strip()
