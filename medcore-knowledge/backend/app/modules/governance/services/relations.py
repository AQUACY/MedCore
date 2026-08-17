from __future__ import annotations

import numpy as np
from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.core.deps import AccessContext
from app.modules.governance.models.document import Document, DocumentRelationship
from app.modules.governance.models.taxonomy import RelationshipType
from app.modules.retrieval.models.chunk import Chunk, ChunkEmbedding
from app.modules.retrieval.services.vectors import get_vector_index
from app.shared.services.access import document_visible
from app.shared.services.audit import write_audit


def _visible(ctx: AccessContext, doc: Document | None) -> bool:
    if not doc or doc.is_deleted:
        return False
    version = doc.current_version or doc.latest_version
    return document_visible(ctx, doc, version, doc.classification)


def _load_doc(db: Session, ref: str) -> Document:
    doc = (
        db.query(Document)
        .options(
            joinedload(Document.current_version),
            joinedload(Document.latest_version),
            joinedload(Document.classification),
            joinedload(Document.department),
            joinedload(Document.document_type),
        )
        .filter(Document.document_ref == ref, Document.is_deleted.is_(False))
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


def relationship_types(db: Session) -> list[dict]:
    rows = db.query(RelationshipType).filter(RelationshipType.is_active.is_(True)).order_by(RelationshipType.name).all()
    return [{"id": r.id, "code": r.code, "name": r.name, "inverse_code": r.inverse_code} for r in rows]


def list_related(db: Session, ctx: AccessContext, ref: str) -> dict:
    doc = _load_doc(db, ref)
    if not _visible(ctx, doc):
        raise HTTPException(status_code=404, detail="Document not found")
    linked_ids: set[int] = set()
    explicit = []
    rows = (
        db.query(DocumentRelationship)
        .filter(DocumentRelationship.from_document_id == doc.id)
        .all()
    )
    type_by_id = {t.id: t for t in db.query(RelationshipType).all()}
    for row in rows:
        other = _load_by_id(db, row.to_document_id)
        if not _visible(ctx, other):
            continue
        linked_ids.add(other.id)
        rel = type_by_id.get(row.relationship_type_id)
        explicit.append(_item(other, kind="linked", label=rel.name if rel else "Related", type_code=rel.code if rel else None, rel_id=row.id, note=row.note))
    similar = _similar(db, ctx, doc, exclude=linked_ids | {doc.id})
    return {"items": explicit + similar}


def add_related(db: Session, ctx: AccessContext, ref: str, *, to_ref: str, type_code: str, note: str | None) -> dict:
    if not ctx.has("document.relate") and not ctx.is_admin:
        raise HTTPException(status_code=403, detail="Missing permission")
    source = _load_doc(db, ref)
    target = _load_doc(db, to_ref)
    if not _visible(ctx, source) or not _visible(ctx, target):
        raise HTTPException(status_code=404, detail="Document not found")
    if source.id == target.id:
        raise HTTPException(status_code=400, detail="A document cannot relate to itself")
    rel = db.query(RelationshipType).filter(RelationshipType.code == type_code, RelationshipType.is_active.is_(True)).first()
    if not rel:
        raise HTTPException(status_code=400, detail="Unknown relationship type")
    _upsert_link(db, source.id, target.id, rel.id, ctx.user_id, note)
    if rel.inverse_code and rel.inverse_code != rel.code:
        inv = db.query(RelationshipType).filter(RelationshipType.code == rel.inverse_code).first()
        if inv:
            _upsert_link(db, target.id, source.id, inv.id, ctx.user_id, note)
    write_audit(db, actor_user_id=ctx.user_id, action="document.relate", entity_type="document", entity_id=ref, context={"to": to_ref, "type": type_code})
    db.commit()
    return list_related(db, ctx, ref)


def remove_related(db: Session, ctx: AccessContext, ref: str, rel_id: int) -> dict:
    if not ctx.has("document.relate") and not ctx.is_admin:
        raise HTTPException(status_code=403, detail="Missing permission")
    source = _load_doc(db, ref)
    if not _visible(ctx, source):
        raise HTTPException(status_code=404, detail="Document not found")
    row = db.query(DocumentRelationship).filter(DocumentRelationship.id == rel_id, DocumentRelationship.from_document_id == source.id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Relationship not found")
    rel = db.query(RelationshipType).filter(RelationshipType.id == row.relationship_type_id).first()
    other_id = row.to_document_id
    db.delete(row)
    if rel and rel.inverse_code:
        inv = db.query(RelationshipType).filter(RelationshipType.code == rel.inverse_code).first()
        if inv:
            mirror = (
                db.query(DocumentRelationship)
                .filter(
                    DocumentRelationship.from_document_id == other_id,
                    DocumentRelationship.to_document_id == source.id,
                    DocumentRelationship.relationship_type_id == inv.id,
                )
                .first()
            )
            if mirror:
                db.delete(mirror)
    write_audit(db, actor_user_id=ctx.user_id, action="document.unrelate", entity_type="document", entity_id=ref)
    db.commit()
    return list_related(db, ctx, ref)


def _upsert_link(db: Session, from_id: int, to_id: int, type_id: int, user_id: int | None, note: str | None) -> None:
    existing = (
        db.query(DocumentRelationship)
        .filter(
            DocumentRelationship.from_document_id == from_id,
            DocumentRelationship.to_document_id == to_id,
            DocumentRelationship.relationship_type_id == type_id,
        )
        .first()
    )
    if existing:
        existing.note = note
        return
    db.add(DocumentRelationship(from_document_id=from_id, to_document_id=to_id, relationship_type_id=type_id, created_by=user_id, note=note))


def _load_by_id(db: Session, doc_id: int) -> Document | None:
    return (
        db.query(Document)
        .options(
            joinedload(Document.current_version),
            joinedload(Document.latest_version),
            joinedload(Document.classification),
            joinedload(Document.department),
            joinedload(Document.document_type),
        )
        .filter(Document.id == doc_id, Document.is_deleted.is_(False))
        .first()
    )


def _item(doc: Document, *, kind: str, label: str, type_code: str | None, rel_id: int | None, note: str | None, score: float | None = None) -> dict:
    version = doc.current_version or doc.latest_version
    return {
        "id": rel_id,
        "kind": kind,
        "type_code": type_code,
        "label": label,
        "note": note,
        "score": score,
        "document_ref": doc.document_ref,
        "title": doc.title,
        "department": doc.department.name if doc.department else "",
        "document_type": doc.document_type.code if doc.document_type else "",
        "status": doc.lifecycle_state,
        "version": version.version_label if version else None,
    }


def _similar(db: Session, ctx: AccessContext, doc: Document, exclude: set[int]) -> list[dict]:
    version = doc.current_version or doc.latest_version
    if not version:
        return []
    chunk_ids = [row[0] for row in db.query(Chunk.id).filter(Chunk.document_version_id == version.id).all()]
    if not chunk_ids:
        return []
    rows = db.query(ChunkEmbedding).filter(ChunkEmbedding.chunk_id.in_(chunk_ids)).all()
    if not rows:
        return []
    vectors = [np.frombuffer(r.vector, dtype=np.float32) for r in rows if r.vector]
    if not vectors:
        return []
    mean = np.mean(np.vstack(vectors), axis=0)
    candidates = (
        db.query(Document)
        .options(
            joinedload(Document.current_version),
            joinedload(Document.latest_version),
            joinedload(Document.classification),
            joinedload(Document.department),
            joinedload(Document.document_type),
        )
        .filter(Document.is_deleted.is_(False), Document.lifecycle_state.in_(["effective", "under_review"]))
        .all()
    )
    allowed = {d.id for d in candidates if d.id not in exclude and _visible(ctx, d)}
    hits = get_vector_index().query(mean, document_ids=allowed, top_k=8)
    seen: set[int] = set()
    out = []
    by_id = {d.id: d for d in candidates}
    for hit in hits:
        if hit.document_id in seen or hit.score < 0.42:
            continue
        other = by_id.get(hit.document_id)
        if not other:
            continue
        seen.add(hit.document_id)
        out.append(_item(other, kind="similar", label="Similar", type_code=None, rel_id=None, note=None, score=round(hit.score, 3)))
        if len(out) >= 5:
            break
    return out
