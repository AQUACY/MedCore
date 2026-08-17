from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import AccessContext
from app.modules.events.models.event import Event
from app.modules.events.services.events import _event
from app.modules.governance.models.document import Document
from app.modules.retrieval.models.chunk import Chunk
from app.modules.retrieval.services import llm
from app.modules.retrieval.services.export_doc import markdown_to_docx, markdown_to_pdf
from app.modules.retrieval.services.extract import extract
from app.modules.retrieval.services.magic import sniff_mime
from app.modules.retrieval.services.search import search as keyword_search
from app.shared.services.audit import write_audit

DEFAULT_OUTLINE = """# Meeting brief
## Attendance
## Presentations by unit
## Discussion and questions
## Findings
## Actions
"""

SYSTEM = (
    "You are MedCore Knowledge, a hospital assistant. "
    "Use only the EVIDENCE. If a fact is not in the evidence, say it was not recorded. "
    "Do not invent attendance, diagnoses, questions, or findings. "
    "Do not infer an answer from unrelated policies. "
    "If the evidence does not mention the subject of the question, say you could not find an authoritative document. "
    "Never write 'inferred from related policies'. "
    "Write clear clinical English. Prefer headings and short bullets."
)

STOP = {
    "what", "which", "when", "where", "who", "why", "how", "the", "and", "for", "this",
    "that", "with", "from", "into", "about", "purpose", "process", "procedure", "policy",
    "hospital", "staff", "patient", "current", "official", "please", "give", "tell",
}
GENERIC = {"purpose", "process", "procedure", "policy", "management", "hospital", "staff"}


def ask(
    db: Session,
    ctx: AccessContext,
    *,
    q: str,
    event_id: int | None = None,
    template_bytes: bytes | None = None,
    template_name: str | None = None,
    template_mime: str | None = None,
) -> dict:
    question = (q or "").strip()
    outline = _outline_from_template(template_bytes, template_name, template_mime) if template_bytes else ""
    citations: list[dict] = []
    if event_id:
        event = _event(db, event_id, ctx)
        evidence = _event_evidence(event)
        citations = _event_citations(event)
        if not question:
            question = f"Write a brief of the meeting '{event.title}' for clinical care and peer review."
        if not outline:
            outline = DEFAULT_OUTLINE
        answer, grounding, refused, reason, llm_used = _generate(
            question=question,
            evidence=evidence,
            outline=outline,
            fallback=evidence,
        )
        export_id = _store_exports(ctx.user_id, answer, event.title)
        write_audit(
            db,
            actor_user_id=ctx.user_id,
            action="ask.event",
            entity_type="event",
            entity_id=str(event.id),
            context={"q": question[:300], "template": template_name, "llm": llm_used},
        )
        db.commit()
        return _payload(answer, grounding, refused, reason, citations, event, export_id, bool(template_bytes), llm_used)

    if not question:
        return _payload(
            "Ask a question, or tag a meeting and ask for a brief.",
            "none",
            True,
            "insufficient_evidence",
            [],
            None,
            None,
            False,
            False,
        )

    result = keyword_search(db, ctx, q=question, filters={"status": "effective"}, page=1, page_size=8)
    on_topic = [item for item in result["items"] if _on_topic(question, item)]
    if not on_topic:
        drafts = _matching_drafts(db, ctx, question)
        extra = ""
        if drafts:
            extra = " A draft you can see — " + "; ".join(f"{d['document_ref']} ({d['title']})" for d in drafts[:3]) + " — is not yet effective, so it is not official policy."
        message = (
            "I could not find an effective document that answers this. "
            "I will not guess from unrelated policies."
            + extra
        )
        write_audit(
            db,
            actor_user_id=ctx.user_id,
            action="ask.knowledge",
            entity_type="search",
            entity_id=question[:80],
            context={"llm": False, "hits": 0, "refused": "off_topic"},
        )
        db.commit()
        return _payload(message, "none", True, "insufficient_evidence", [], None, None, bool(template_bytes), False)
    evidence_bits = []
    for item in on_topic:
        source = item.get("source") or {}
        excerpt = _evidence_excerpt(db, item, question) or item.get("snippet") or ""
        paragraph = _paragraph(excerpt) or source.get("paragraph")
        page = source.get("page")
        section = source.get("section")
        filename = source.get("file")
        citations.append(
            _citation(
                document_id=item["document_id"],
                title=item["title"],
                version=item.get("version"),
                status=item.get("status"),
                effective_date=item.get("effective_date"),
                department=item.get("department"),
                file=filename,
                paragraph=paragraph,
                page=page,
                section=section,
            )
        )
        loc = ""
        if filename:
            loc += f" file {filename}"
        if section:
            loc += f" §{section}"
        if page:
            loc += f" p.{page}"
        evidence_bits.append(f"{item['document_id']} {item['title']} ({item['status']}{loc}): {excerpt}")
    evidence = "\n\n".join(evidence_bits)
    fallback = (
        "I can only answer from documents you are allowed to see. "
        "Open the cited documents below, or tag a meeting to ask for a brief of its files."
    )
    answer, grounding, refused, reason, llm_used = _generate(
        question=question,
        evidence=evidence,
        outline=outline,
        fallback=fallback,
    )
    export_id = _store_exports(ctx.user_id, answer, "Knowledge answer") if answer and not refused else None
    write_audit(
        db,
        actor_user_id=ctx.user_id,
        action="ask.knowledge",
        entity_type="search",
        entity_id=question[:80],
        context={"llm": llm_used, "hits": len(citations)},
    )
    db.commit()
    return _payload(answer, grounding, refused, reason, citations, None, export_id, bool(template_bytes), llm_used)


def export_path(user_id: int, export_id: str, fmt: str) -> tuple[Path, str, str]:
    if not re.fullmatch(r"[a-f0-9]{32}", export_id or ""):
        raise FileNotFoundError("Export not found")
    meta = _export_dir() / f"{export_id}.json"
    if not meta.exists():
        raise FileNotFoundError("Export not found")
    info = json.loads(meta.read_text(encoding="utf-8"))
    if info.get("user_id") != user_id:
        raise FileNotFoundError("Export not found")
    ext = "pdf" if fmt == "pdf" else "docx"
    path = _export_dir() / f"{export_id}.{ext}"
    if not path.exists():
        raise FileNotFoundError("Export not found")
    mime = (
        "application/pdf"
        if ext == "pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    name = f"{info.get('title', 'brief')}.{ext}"
    return path, name, mime


def _payload(answer, grounding, refused, reason, citations, event, export_id, template_used, llm_used) -> dict:
    return {
        "answer": answer,
        "grounding": grounding,
        "refused": refused,
        "refusal_reason": reason,
        "citations": citations,
        "event_id": event.id if event else None,
        "event_title": event.title if event else None,
        "export_id": export_id,
        "template_used": template_used,
        "llm_used": llm_used,
    }


def _topic_terms(q: str) -> list[str]:
    return [t.lower() for t in re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}", q or "") if t.lower() not in STOP]


def _on_topic(question: str, item: dict) -> bool:
    terms = [t for t in _topic_terms(question) if t not in GENERIC]
    blob = f"{item.get('title') or ''} {item.get('snippet') or ''} {item.get('document_id') or ''}".lower()
    if not terms:
        return float(item.get("relevance") or 0) >= 0.55
    hits = sum(1 for t in terms if t in blob)
    return hits >= 1 or (float(item.get("relevance") or 0) >= 0.75 and hits >= 1)


def _evidence_excerpt(db: Session, item: dict, question: str) -> str:
    terms = [t for t in _topic_terms(question) if t not in GENERIC]
    doc = db.query(Document).filter(Document.document_ref == item.get("document_id")).first()
    if not doc:
        return item.get("snippet") or ""
    chunks = db.query(Chunk).filter(Chunk.document_id == doc.id).order_by(Chunk.ordinal).all()
    picked = []
    for chunk in chunks:
        blob = (chunk.text or "").lower()
        if terms and any(t in blob for t in terms):
            picked.append(chunk.text.strip())
        if len(picked) >= 4:
            break
    if not picked and chunks:
        picked = [c.text.strip() for c in chunks[:2] if c.text]
    return "\n\n".join(picked)[:3500]


def _matching_drafts(db: Session, ctx: AccessContext, question: str) -> list[dict]:
    terms = [t for t in _topic_terms(question) if t not in GENERIC]
    if not terms:
        return []
    q = db.query(Document).filter(
        Document.is_deleted.is_(False),
        Document.lifecycle_state.in_(["draft", "revision_required", "in_review", "submitted"]),
    )
    if ctx.facility_id and not ctx.is_admin:
        q = q.filter(Document.facility_id == ctx.facility_id)
    if not ctx.is_admin:
        q = q.filter(or_(Document.owner_user_id == ctx.user_id, Document.author_user_id == ctx.user_id))
    found = []
    for doc in q.limit(40).all():
        blob = f"{doc.document_ref} {doc.title} {doc.keywords or ''}".lower()
        if any(t in blob for t in terms):
            found.append({"document_ref": doc.document_ref, "title": doc.title})
    return found


def _generate(*, question: str, evidence: str, outline: str, fallback: str) -> tuple[str, str, bool, str | None, bool]:
    if not evidence.strip() or evidence.startswith("No visible"):
        return fallback, "none", True, "no_visible_results", False
    user = (
        f"QUESTION:\n{question}\n\n"
        f"EVIDENCE:\n{evidence[:2800]}\n\n"
        f"OUTPUT STRUCTURE:\n{outline or 'Use short headings and bullets.'}\n\n"
        "Fill the structure from the evidence only. Keep the heading names."
    )
    text = llm.chat(SYSTEM, user)
    if text:
        return text, "high" if len(evidence) > 400 else "medium", False, None, True
    why = llm.last_error() or "The local assistant was offline."
    note = (
        f"_{why} This extract comes only from the files you can see. "
        "Download Word or PDF to edit._\n"
    )
    if outline:
        extractive = f"{outline.strip()}\n\n## Source extract\n{note}\n{fallback}"
    else:
        extractive = f"{note}\n{fallback}"
    return extractive, "extractive", False, "llm_unavailable", False


def _event_evidence(event: Event) -> str:
    present = [a for a in event.attendance if a.present]
    lines = [
        f"Meeting: {event.title}",
        f"Kind: {event.kind.replace('_', ' ')}",
        f"Date: {event.scheduled_on or 'not recorded'}",
        f"Venue: {event.venue or 'not recorded'}",
        f"Chair: {event.chair_name or 'not recorded'}",
        f"Units invited: {', '.join(inv.unit.name for inv in event.invitees if inv.unit) or 'none'}",
        f"Attendance recorded: {len(present)}",
    ]
    if present:
        lines.append("Present:")
        for row in present:
            unit = row.unit.name if row.unit else ""
            extra = " · ".join(p for p in [row.designation, unit] if p)
            lines.append(f"- {row.full_name}" + (f" ({extra})" if extra else ""))
    presentations = [a for a in event.assets if a.kind == "presentation"]
    lines.append(f"Presentations: {len(presentations)}")
    for asset in presentations:
        unit = asset.unit.name if asset.unit else "Unassigned unit"
        lines.append(f"### {unit} — {asset.title}")
        body = (asset.extracted_text or asset.notes or "").strip()
        lines.append(body[:1800] if body else "No extractable text in this file.")
    minutes = [a for a in event.assets if a.kind == "minutes"]
    lines.append(f"Minutes files: {len(minutes)}")
    for asset in minutes:
        lines.append(f"### Minutes: {asset.title}")
        body = (asset.extracted_text or asset.notes or "").strip()
        lines.append(body[:4000] if body else "Minutes file stored but text could not be extracted.")
    return "\n".join(lines)


def _paragraph(text: str | None, limit: int = 320) -> str | None:
    if not text:
        return None
    cleaned = " ".join(str(text).split())
    if not cleaned:
        return None
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit].rsplit(" ", 1)[0] + "…"


def _citation(
    *,
    document_id: str,
    title: str,
    version: str | None = None,
    status: str | None = None,
    effective_date: str | None = None,
    department: str | None = None,
    file: str | None = None,
    paragraph: str | None = None,
    page: int | None = None,
    section: str | None = None,
) -> dict:
    source = {"file": file, "paragraph": paragraph, "section": section, "page": page}
    return {
        "document_id": document_id,
        "title": title,
        "version": version,
        "status": status,
        "effective_date": effective_date,
        "department": department,
        "file": file,
        "paragraph": paragraph,
        "page": page,
        "section": section,
        "source": source,
    }


def _event_citations(event: Event) -> list[dict]:
    items = []
    for asset in event.assets:
        stored = asset.stored_file
        filename = stored.original_filename if stored else None
        items.append(
            _citation(
                document_id=f"event:{event.id}:asset:{asset.id}",
                title=asset.title,
                status=asset.kind,
                effective_date=str(event.scheduled_on) if event.scheduled_on else None,
                department=asset.unit.name if asset.unit else None,
                file=filename or asset.title,
                paragraph=_paragraph(asset.extracted_text or asset.notes),
                section=asset.kind,
            )
        )
    return items


def _outline_from_template(data: bytes, filename: str | None, mime: str | None) -> str:
    sniffed = sniff_mime(data, mime, filename)
    extracted = extract(data, sniffed, None)
    text = (extracted.text or "").strip()
    if not text:
        return DEFAULT_OUTLINE
    headings = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            headings.append(stripped)
        elif re.match(r"^[A-Z][A-Za-z0-9 /&-]{2,80}$", stripped) and len(stripped.split()) <= 8:
            headings.append("## " + stripped)
    if headings:
        return "\n".join(headings[:40])
    return text[:2500]


def _export_dir() -> Path:
    path = get_settings().storage_path / "ask-exports"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _store_exports(user_id: int, markdown: str, title: str) -> str:
    export_id = uuid.uuid4().hex
    folder = _export_dir()
    safe_title = re.sub(r"[^A-Za-z0-9._-]+", "_", title).strip("_") or "brief"
    (folder / f"{export_id}.docx").write_bytes(markdown_to_docx(markdown, title))
    (folder / f"{export_id}.pdf").write_bytes(markdown_to_pdf(markdown, title))
    (folder / f"{export_id}.json").write_text(
        json.dumps({"user_id": user_id, "title": safe_title}),
        encoding="utf-8",
    )
    return export_id
