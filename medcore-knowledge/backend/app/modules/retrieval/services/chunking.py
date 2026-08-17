from __future__ import annotations

import re
from dataclasses import dataclass

from app.modules.retrieval.services.extract import Extracted

HEADING = re.compile(r"^(#{1,6})\s+(.+)$", re.M)
PAGE_HEADING = re.compile(r"^page\s+(\d+)\b", re.I)


def page_from_heading(title: str | None, explicit: int | None = None) -> int | None:
    if explicit:
        return int(explicit)
    if not title:
        return None
    match = PAGE_HEADING.match(str(title).strip())
    return int(match.group(1)) if match else None
TARGET_CHARS = 1600
OVERLAP_CHARS = 240


@dataclass
class ChunkDraft:
    ordinal: int
    text: str
    section_path: str | None
    section_title: str | None
    page_from: int | None
    page_to: int | None
    chunk_kind: str
    token_count: int


def _tokens(text: str) -> int:
    return max(1, len(text.split()))


def _pack(paragraphs: list[str], section_path: str | None, section_title: str | None, page: int | None, start: int) -> list[ChunkDraft]:
    drafts: list[ChunkDraft] = []
    buf = ""
    ordinal = start
    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        candidate = f"{buf}\n\n{para}".strip() if buf else para
        if len(candidate) <= TARGET_CHARS:
            buf = candidate
            continue
        if buf:
            overlap = buf[-OVERLAP_CHARS:] if len(buf) > OVERLAP_CHARS else ""
            drafts.append(
                ChunkDraft(ordinal, buf, section_path, section_title, page, page, "prose", _tokens(buf))
            )
            ordinal += 1
            buf = f"{overlap}\n\n{para}".strip() if overlap else para
        else:
            drafts.append(
                ChunkDraft(ordinal, para[: TARGET_CHARS + 200], section_path, section_title, page, page, "prose", _tokens(para))
            )
            ordinal += 1
            buf = ""
    if buf and len(buf) >= 12:
        drafts.append(ChunkDraft(ordinal, buf, section_path, section_title, page, page, "prose", _tokens(buf)))
    return drafts


def chunk_extracted(extracted: Extracted) -> list[ChunkDraft]:
    drafts: list[ChunkDraft] = []
    text = extracted.text or ""
    headings = list(HEADING.finditer(text))
    if not headings:
        drafts.extend(_pack([p for p in re.split(r"\n\s*\n", text) if p.strip()], None, None, None, 1))
    else:
        spans = []
        if headings[0].start() > 0:
            spans.append((None, None, text[: headings[0].start()]))
        for i, match in enumerate(headings):
            end = headings[i + 1].start() if i + 1 < len(headings) else len(text)
            title = match.group(2).strip()
            path = title[:80]
            body = text[match.end() : end]
            spans.append((path, title, body))
        ordinal = 1
        for path, title, body in spans:
            packed = _pack(
                [p for p in re.split(r"\n\s*\n", body) if p.strip()],
                path,
                title,
                page_from_heading(title),
                ordinal,
            )
            drafts.extend(packed)
            ordinal = (packed[-1].ordinal + 1) if packed else ordinal
    for table in extracted.tables:
        linear = table.linearised().strip()
        if not linear:
            continue
        drafts.append(
            ChunkDraft(
                ordinal=len(drafts) + 1,
                text=linear,
                section_path=(table.section or "table")[:80],
                section_title=table.section,
                page_from=table.page,
                page_to=table.page,
                chunk_kind="table",
                token_count=_tokens(linear),
            )
        )
    cleaned = [d for d in drafts if d.text.strip()]
    for i, d in enumerate(cleaned, start=1):
        d.ordinal = i
    return cleaned
