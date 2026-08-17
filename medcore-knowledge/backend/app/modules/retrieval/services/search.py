from __future__ import annotations

import json
import re
from collections import Counter
from datetime import date

from sqlalchemy import or_, text
from sqlalchemy.orm import Session, joinedload

from app.core.deps import AccessContext
from app.modules.analytics.models.analytics import SearchQueryLog
from app.modules.governance.models.document import Document, DocumentVersion
from app.modules.governance.models.taxonomy import Classification, DocumentType
from app.modules.retrieval.models.chunk import Chunk
from app.modules.retrieval.services.chunking import page_from_heading
from app.modules.retrieval.services.embed import embed_query, model_available
from app.modules.retrieval.services.vectors import get_vector_index
from app.shared.models.organization import Department
from app.shared.services.access import document_visible

REF_RE = re.compile(r"\b([A-Za-z]{2,8}-[A-Za-z0-9]{2,12}-[A-Za-z]{2,8}-\d{3})\b")
QUOTE_RE = re.compile(r'"([^"]+)"')
TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{2,}")
FT_SAFE = re.compile(r"[^A-Za-z0-9_+\-\" ]+")
TYPE_HINTS = {
    "sop": "SOP",
    "sops": "SOP",
    "policy": "POL",
    "policies": "POL",
    "guideline": "GL",
    "guidelines": "GL",
    "form": "FRM",
    "forms": "FRM",
    "procedure": "PROC",
    "process": "PROC",
}
AUTHORITY = {
    "effective": 1.0,
    "under_review": 0.55,
    "published": 0.4,
    "approved": 0.35,
    "superseded": 0.1,
}


def _boolean_query(q: str) -> str | None:
    phrases = QUOTE_RE.findall(q)
    rest = QUOTE_RE.sub(" ", q)
    tokens = [t for t in TOKEN_RE.findall(rest) if len(t) >= 4]
    parts = [f'"{p}"' for p in phrases] + [f"+{t}*" for t in tokens]
    if not parts:
        return None
    raw = " ".join(parts)
    return FT_SAFE.sub(" ", raw).strip() or None


def _snippet(text: str, q: str, width: int = 180) -> str:
    lower = text.lower()
    needle = next((t.lower() for t in TOKEN_RE.findall(q) if t.lower() in lower), None)
    if not needle:
        return text[:width].rsplit(" ", 1)[0] + ("…" if len(text) > width else "")
    idx = lower.find(needle)
    start = max(0, idx - 50)
    chunk = text[start : start + width]
    if start:
        chunk = "…" + chunk
    if start + width < len(text):
        chunk = chunk.rsplit(" ", 1)[0] + "…"
    return chunk


def _guess_type(q: str) -> str | None:
    tokens = {t.lower() for t in TOKEN_RE.findall(q)}
    for token, code in TYPE_HINTS.items():
        if token in tokens:
            return code
    return None


def _recency(effective: date | None) -> float:
    if not effective:
        return 0.3
    days = (date.today() - effective).days
    if days < 0:
        return 1.0
    return max(0.0, 1.0 - days / 1825.0)


def _visible_docs(db: Session, ctx: AccessContext, rows: list[Document]) -> dict[int, Document]:
    out: dict[int, Document] = {}
    for doc in rows:
        version = doc.current_version or doc.latest_version
        if document_visible(ctx, doc, version, doc.classification):
            out[doc.id] = doc
    return out


def _candidate_query(db: Session, ctx: AccessContext, filters: dict, include_historical: bool):
    status = (filters.get("status") or "effective").lower()
    type_code = (filters.get("type") or "").upper() or None
    department = filters.get("department")
    department_id = filters.get("department_id")
    query = (
        db.query(Document)
        .options(
            joinedload(Document.document_type),
            joinedload(Document.classification),
            joinedload(Document.department),
            joinedload(Document.owner),
            joinedload(Document.current_version).joinedload(DocumentVersion.stored_file),
            joinedload(Document.latest_version).joinedload(DocumentVersion.stored_file),
        )
        .join(Classification, Document.classification_id == Classification.id)
        .filter(Document.is_deleted.is_(False), Classification.level <= ctx.max_classification_level)
    )
    if ctx.facility_id and not ctx.is_admin:
        query = query.filter(Document.facility_id == ctx.facility_id)
    if status and status != "any":
        query = query.filter(Document.lifecycle_state == status)
    elif not include_historical:
        query = query.filter(Document.lifecycle_state.in_(["effective", "under_review"]))
    if type_code:
        query = query.join(DocumentType).filter(DocumentType.code == type_code)
    if department_id:
        query = query.filter(Document.department_id == int(department_id))
    elif department:
        query = query.join(Department, Document.department_id == Department.id).filter(
            or_(Department.name == department, Department.code == str(department).upper())
        )
    return query


def _filename(doc: Document) -> str | None:
    version = doc.current_version or doc.latest_version
    stored = version.stored_file if version else None
    return stored.original_filename if stored else None


def _paragraph(text: str | None, limit: int = 280) -> str | None:
    if not text:
        return None
    cleaned = " ".join(str(text).split())
    if not cleaned:
        return None
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit].rsplit(" ", 1)[0] + "…"


def search(
    db: Session,
    ctx: AccessContext,
    *,
    q: str,
    filters: dict | None = None,
    include_historical: bool = False,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    filters = filters or {}
    page = max(1, int(page or 1))
    page_size = min(max(1, int(page_size or 20)), 100)
    q = (q or "").strip()
    visible = _visible_docs(db, ctx, _candidate_query(db, ctx, filters, include_historical).all())
    allowed = set(visible.keys())
    keyword: dict[int, dict] = {}
    semantic: dict[int, dict] = {}
    exact_ids: set[int] = set()
    guessed_type = _guess_type(q)

    if q:
        ref_match = REF_RE.search(q)
        if ref_match:
            ref = ref_match.group(1).upper()
            for doc in visible.values():
                if doc.document_ref == ref:
                    exact_ids.add(doc.id)
                    keyword[doc.id] = {
                        "score": 1.0,
                        "snippet": doc.description,
                        "section": None,
                        "page": None,
                    }

        needle = q.lower()
        for doc in visible.values():
            blob = " ".join(p for p in [doc.title, doc.document_ref, doc.keywords, doc.description, doc.tags] if p)
            if needle not in blob.lower():
                continue
            prev = keyword.get(doc.id, {"score": 0.0})
            title_hit = needle in (doc.title or "").lower() or doc.document_ref.upper() in q.upper()
            keyword[doc.id] = {
                "score": max(float(prev.get("score") or 0), 1.0 if title_hit else 0.7),
                "snippet": prev.get("snippet") or doc.description,
                "section": prev.get("section"),
                "page": prev.get("page"),
            }

        bq = _boolean_query(q)
        if bq and allowed:
            try:
                rows = db.execute(
                    text(
                        """
                        SELECT document_id, section_title, page_from, SUBSTRING(text, 1, 280) AS snippet,
                               MATCH(text) AGAINST(:q IN BOOLEAN MODE) AS score
                        FROM chunks
                        WHERE MATCH(text) AGAINST(:q IN BOOLEAN MODE)
                        ORDER BY score DESC
                        LIMIT 80
                        """
                    ),
                    {"q": bq},
                ).fetchall()
            except Exception:
                rows = []
            for row in rows:
                doc_id = int(row[0])
                if doc_id not in allowed:
                    continue
                ft = min(float(row[4] or 0) / 8.0, 1.0)
                prev = keyword.get(doc_id)
                if not prev or ft > float(prev["score"]):
                    keyword[doc_id] = {
                        "score": max(ft, float(prev["score"]) if prev else 0.0),
                        "snippet": row[3],
                        "section": row[1],
                        "page": row[2],
                    }

        if not keyword:
            for token in TOKEN_RE.findall(q):
                if len(token) <= 4:
                    continue
                fuzzy = token[:-1].lower()
                for doc in visible.values():
                    blob = f"{doc.title} {doc.keywords or ''}".lower()
                    if fuzzy in blob:
                        keyword.setdefault(
                            doc.id,
                            {"score": 0.35, "snippet": doc.description, "section": None, "page": None},
                        )

    index = get_vector_index()
    semantic_ready = index.has_vectors() and model_available()
    if q and allowed and semantic_ready:
        vector = embed_query(q)
        if vector is not None:
            hits = index.query(vector, document_ids=allowed, top_k=50)
            chunk_ids = [hit.chunk_id for hit in hits]
            chunks = {c.id: c for c in db.query(Chunk).filter(Chunk.id.in_(chunk_ids)).all()} if chunk_ids else {}
            for hit in hits:
                if hit.score < 0.42 and hit.document_id not in keyword:
                    continue
                chunk = chunks.get(hit.chunk_id)
                prev = semantic.get(hit.document_id)
                if prev and hit.score <= float(prev["score"]):
                    continue
                semantic[hit.document_id] = {
                    "score": max(0.0, min(hit.score, 1.0)),
                    "snippet": (chunk.text if chunk else None),
                    "section": chunk.section_title if chunk else None,
                    "page": chunk.page_from if chunk else None,
                }

    ranked_ids = set(keyword) | set(semantic) | (set(visible) if not q else set())
    if not q:
        ranked_ids = set(visible)

    scored: list[tuple[int, float, dict]] = []
    for doc_id in ranked_ids:
        doc = visible.get(doc_id)
        if not doc:
            continue
        version = doc.current_version or doc.latest_version
        kw = keyword.get(doc_id, {})
        sem = semantic.get(doc_id, {})
        authority = AUTHORITY.get(doc.lifecycle_state, 0.2)
        keyword_n = 1.0 if doc_id in exact_ids else float(kw.get("score") or 0.0)
        semantic_n = float(sem.get("score") or 0.0)
        current = 1.0 if version and doc.current_version_id == version.id else 0.45
        dept = 1.0 if ctx.department_id and doc.department_id == ctx.department_id else 0.0
        type_aff = 1.0 if guessed_type and doc.document_type and doc.document_type.code == guessed_type else 0.0
        recency = _recency(version.effective_date if version else None)
        final = (
            3.0 * authority
            + 2.0 * keyword_n
            + 1.5 * semantic_n
            + 1.5 * current
            + 0.8 * dept
            + 0.5 * type_aff
            + 0.3 * recency
        )
        if doc_id in exact_ids:
            final += 50.0
        source = sem if semantic_n >= keyword_n and sem else kw
        scored.append((doc_id, final, source))

    scored.sort(key=lambda item: item[1], reverse=True)
    if not q:
        scored = [(doc.id, 1.0, {"snippet": doc.description, "section": None, "page": None}) for doc in sorted(visible.values(), key=lambda d: d.title)]

    total = len(scored)
    start = (page - 1) * page_size
    window = scored[start : start + page_size]
    facet_source = visible if not q else {i: visible[i] for i, _, _ in scored if i in visible}
    facet_dept: Counter[str] = Counter()
    facet_type: Counter[str] = Counter()
    for doc in facet_source.values():
        facet_dept[doc.department.name if doc.department else ""] += 1
        facet_type[doc.document_type.code if doc.document_type else ""] += 1

    items = []
    for doc_id, score, source in window:
        doc = visible[doc_id]
        version = doc.current_version or doc.latest_version
        snippet = source.get("snippet")
        if q and snippet:
            snippet = _snippet(snippet, q)
        elif q and version and version.markdown_body:
            snippet = _snippet(version.markdown_body, q)
        elif not snippet and version and version.markdown_body:
            snippet = version.markdown_body[:180] + ("…" if len(version.markdown_body) > 180 else "")
        items.append(
            {
                "document_id": doc.document_ref,
                "title": doc.title,
                "version": version.version_label if version else None,
                "status": doc.lifecycle_state,
                "effective_date": str(version.effective_date) if version and version.effective_date else None,
                "department": doc.department.name if doc.department else "",
                "document_type": doc.document_type.code if doc.document_type else "",
                "classification": doc.classification.code if doc.classification else "",
                "owner_name": doc.owner.full_name if doc.owner else None,
                "next_review_date": str(doc.next_review_date) if doc.next_review_date else None,
                "relevance": round(min(score / 10.0, 1.0) if doc_id not in exact_ids else 1.0, 3),
                "source": {
                    "section": source.get("section"),
                    "page": page_from_heading(source.get("section"), source.get("page")),
                    "file": _filename(doc),
                    "paragraph": _paragraph(snippet or source.get("snippet")),
                },
                "snippet": snippet,
            }
        )

    log = SearchQueryLog(
        user_id=ctx.user_id,
        query_text=q[:500],
        filters_json=json.dumps(filters),
        result_count=total,
        top_score=window[0][1] if window else None,
        zero_result=total == 0,
    )
    db.add(log)
    db.commit()

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "facets": {
            "department": [{"value": k, "count": v} for k, v in facet_dept.items() if k],
            "type": [{"value": k, "count": v} for k, v in facet_type.items() if k],
        },
        "semantic_available": semantic_ready,
    }
