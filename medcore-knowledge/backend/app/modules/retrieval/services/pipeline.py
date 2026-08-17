from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.modules.governance.models.document import Document, DocumentVersion, StoredFile
from app.modules.retrieval.models.chunk import Chunk, ChunkEmbedding
from app.modules.retrieval.services.chunking import chunk_extracted
from app.modules.retrieval.services.embed import embed_documents
from app.modules.retrieval.services.extract import extract, is_scanner_junk
from app.modules.retrieval.services.ocr import run_ocr
from app.modules.retrieval.services import jobs as jobsvc
from app.modules.retrieval.services import storage
from app.modules.retrieval.services.vectors import get_vector_index


def index_version(db: Session, version_id: int, *, commit: bool = True) -> DocumentVersion:
    version = (
        db.query(DocumentVersion)
        .options(joinedload(DocumentVersion.stored_file), joinedload(DocumentVersion.document))
        .filter(DocumentVersion.id == version_id)
        .first()
    )
    if not version:
        raise ValueError("version not found")
    version.processing_status = "processing"
    stored: StoredFile | None = version.stored_file
    data = storage.read_bytes(stored.storage_key) if stored else None
    mime = stored.mime_type if stored else None
    extracted = extract(data, mime, None if stored else version.markdown_body)
    if extracted.ocr_needed and data:
        ocr_result = run_ocr(data, mime)
        if ocr_result and ocr_result.text.strip():
            extracted = ocr_result
        elif not extracted.text.strip():
            _drop_version_index(db, version.id)
            if is_scanner_junk(version.markdown_body):
                version.markdown_body = None
            version.processing_status = "ocr_unavailable"
            version.processing_error = (
                "This file looks like a scan (for example CamScanner). "
                "The original is stored. Install Tesseract OCR and retry indexing to make it searchable."
            )
            if commit:
                db.commit()
            return version
    if not extracted.text.strip():
        _drop_version_index(db, version.id)
        if is_scanner_junk(version.markdown_body):
            version.markdown_body = None
        if extracted.ocr_needed:
            version.processing_status = "ocr_unavailable"
            version.processing_error = "No digital text was found in this file. It is stored, but not searchable until OCR is available."
        else:
            version.processing_status = "stored"
            version.processing_error = None
        if commit:
            db.commit()
        return version
    if stored or is_scanner_junk(version.markdown_body):
        version.markdown_body = extracted.text
    if stored and extracted.page_count:
        stored.page_count = extracted.page_count
    version.content_hash = jobsvc.content_hash(extracted.text)
    drafts = chunk_extracted(extracted)
    _drop_version_index(db, version.id)
    doc: Document = version.document
    for draft in drafts:
        db.add(
            Chunk(
                document_id=doc.id,
                document_version_id=version.id,
                ordinal=draft.ordinal,
                text=draft.text,
                token_count=draft.token_count,
                section_path=draft.section_path,
                section_title=draft.section_title,
                page_from=draft.page_from,
                page_to=draft.page_to,
                chunk_kind=draft.chunk_kind,
                department_id=doc.department_id,
                classification_id=doc.classification_id,
                lifecycle_state=version.lifecycle_state,
                effective_date=version.effective_date,
            )
        )
    version.processing_status = "completed"
    version.processing_error = None
    jobsvc.enqueue(db, "embed", version.id, commit=False)
    if commit:
        db.commit()
        db.refresh(version)
    else:
        db.flush()
    return version


def _drop_version_index(db: Session, version_id: int) -> None:
    old_ids = [row[0] for row in db.query(Chunk.id).filter(Chunk.document_version_id == version_id).all()]
    if old_ids:
        db.query(ChunkEmbedding).filter(ChunkEmbedding.chunk_id.in_(old_ids)).delete(synchronize_session=False)
        get_vector_index().remove(old_ids)
    db.query(Chunk).filter(Chunk.document_version_id == version_id).delete(synchronize_session=False)


def reindex_missing(db: Session) -> int:
    versions = (
        db.query(DocumentVersion)
        .filter(DocumentVersion.processing_status.in_(["completed", "not_required", "pending"]))
        .all()
    )
    count = 0
    for version in versions:
        has_chunk = db.query(Chunk.id).filter(Chunk.document_version_id == version.id).first()
        if has_chunk:
            continue
        if not (version.markdown_body or version.stored_file_id):
            continue
        index_version(db, version.id, commit=False)
        count += 1
    if count:
        db.commit()
    return count


def embed_version(db: Session, version_id: int) -> int:
    chunks = db.query(Chunk).filter(Chunk.document_version_id == version_id).order_by(Chunk.ordinal).all()
    if not chunks:
        return 0
    vectors = embed_documents([c.text for c in chunks])
    if vectors is None:
        raise RuntimeError("Embedding model is unavailable")
    model = get_settings().ollama_embed_model
    now = datetime.now(UTC)
    index = get_vector_index()
    existing = {
        row.chunk_id: row
        for row in db.query(ChunkEmbedding).filter(ChunkEmbedding.chunk_id.in_([c.id for c in chunks])).all()
    }
    written = 0
    for chunk, vec in zip(chunks, vectors, strict=False):
        raw = vec.astype("float32").tobytes()
        row = existing.get(chunk.id)
        if row:
            row.model = model
            row.dim = int(vec.size)
            row.vector = raw
            row.created_at = now
        else:
            db.add(
                ChunkEmbedding(
                    chunk_id=chunk.id,
                    model=model,
                    dim=int(vec.size),
                    vector=raw,
                    created_at=now,
                )
            )
        index.upsert(chunk.id, chunk.document_id, vec)
        written += 1
    db.flush()
    return written


def enqueue_missing_embeddings(db: Session) -> int:
    model = get_settings().ollama_embed_model
    version_ids = [row[0] for row in db.query(Chunk.document_version_id).distinct().all()]
    queued = 0
    for version_id in version_ids:
        chunk_n = db.query(func.count(Chunk.id)).filter(Chunk.document_version_id == version_id).scalar() or 0
        emb_n = (
            db.query(func.count(ChunkEmbedding.id))
            .join(Chunk, Chunk.id == ChunkEmbedding.chunk_id)
            .filter(Chunk.document_version_id == version_id, ChunkEmbedding.model == model)
            .scalar()
            or 0
        )
        if chunk_n and emb_n < chunk_n:
            jobsvc.enqueue(db, "embed", version_id, commit=False)
            queued += 1
    if queued:
        db.commit()
    return queued


def sync_chunk_lifecycle(db: Session, version: DocumentVersion) -> None:
    db.query(Chunk).filter(Chunk.document_version_id == version.id).update(
        {
            Chunk.lifecycle_state: version.lifecycle_state,
            Chunk.effective_date: version.effective_date,
        }
    )
