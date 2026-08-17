import hashlib
from datetime import date, timedelta
from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import get_settings
from app.core.deps import AccessContext
from app.modules.governance.models.document import Document, DocumentVersion, StoredFile
from app.modules.governance.models.taxonomy import Classification, DocumentType
from app.modules.governance.schemas.document import DocumentCreate, VersionCreate
from app.modules.governance.services.refs import allocate_document_ref
from app.modules.retrieval.services import jobs as jobsvc
from app.modules.retrieval.services import storage
from app.modules.retrieval.services.magic import sniff_mime
from app.modules.retrieval.services.pipeline import index_version
from app.shared.models.organization import Department, Facility
from app.shared.services.access import document_visible
from app.shared.services.audit import write_audit

settings = get_settings()


def _hash_text(text: str | None) -> str | None:
    if not text:
        return None
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _load_visible(db: Session, ref: str, ctx: AccessContext) -> Document:
    doc = (
        db.query(Document)
        .options(
            selectinload(Document.document_type),
            selectinload(Document.classification),
            selectinload(Document.department),
            selectinload(Document.facility),
            selectinload(Document.owner),
            selectinload(Document.author),
            selectinload(Document.current_version).selectinload(DocumentVersion.stored_file),
            selectinload(Document.latest_version).selectinload(DocumentVersion.stored_file),
        )
        .filter(Document.document_ref == ref, Document.is_deleted.is_(False))
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    version = doc.current_version or doc.latest_version
    if not document_visible(ctx, doc, version, doc.classification):
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


def list_documents(
    db: Session,
    ctx: AccessContext,
    *,
    q: str | None = None,
    department_id: int | None = None,
    type_code: str | None = None,
    status: str | None = "effective",
) -> list[Document]:
    query = (
        db.query(Document)
        .options(
            joinedload(Document.document_type),
            joinedload(Document.classification),
            joinedload(Document.department),
            joinedload(Document.owner),
            joinedload(Document.current_version),
            joinedload(Document.latest_version),
        )
        .filter(Document.is_deleted.is_(False))
    )
    if ctx.facility_id and not ctx.is_admin:
        query = query.filter(Document.facility_id == ctx.facility_id)
    if department_id:
        query = query.filter(Document.department_id == department_id)
    if type_code:
        query = query.join(DocumentType).filter(DocumentType.code == type_code.upper())
    if status and status != "any":
        query = query.filter(Document.lifecycle_state == status)
    if q:
        like = f"%{q}%"
        query = query.filter(
            (Document.title.ilike(like))
            | (Document.document_ref.ilike(like))
            | (Document.keywords.ilike(like))
            | (Document.description.ilike(like))
        )
    rows = query.order_by(Document.title).all()
    visible: list[Document] = []
    for doc in rows:
        version = doc.current_version or doc.latest_version
        if document_visible(ctx, doc, version, doc.classification):
            visible.append(doc)
    return visible


def create_document(db: Session, ctx: AccessContext, payload: DocumentCreate) -> Document:
    department = db.query(Department).filter(Department.id == payload.department_id).first()
    if not department:
        raise HTTPException(status_code=400, detail="Department not found")
    if not ctx.is_admin and ctx.department_id and payload.department_id != ctx.department_id:
        raise HTTPException(status_code=400, detail="You can only file documents in your department")
    facility = db.query(Facility).filter(Facility.id == department.facility_id).first()
    if not facility:
        raise HTTPException(status_code=400, detail="Facility not found")
    doc_type = (
        db.query(DocumentType)
        .filter(DocumentType.code == payload.document_type_code.upper(), DocumentType.is_active.is_(True))
        .first()
    )
    if not doc_type:
        raise HTTPException(status_code=400, detail="Unknown document type")
    classification = (
        db.query(Classification)
        .filter(Classification.code == payload.classification_code.lower(), Classification.is_active.is_(True))
        .first()
    )
    if not classification:
        raise HTTPException(status_code=400, detail="Unknown classification")

    ref = allocate_document_ref(db, facility=facility, department=department, document_type=doc_type)
    owner_id = payload.owner_user_id or ctx.user_id
    review_months = (
        payload.review_period_months
        or doc_type.default_review_period_months
        or settings.default_review_period_months
    )
    doc = Document(
        document_ref=ref,
        title=payload.title,
        subtitle=payload.subtitle,
        description=payload.description,
        document_type_id=doc_type.id,
        facility_id=facility.id,
        department_id=department.id,
        owner_user_id=owner_id,
        author_user_id=ctx.user_id,
        classification_id=classification.id,
        visibility_scope=payload.visibility_scope if payload.visibility_scope in {"hospital", "department"} else "hospital",
        sensitivity_level=classification.level,
        lifecycle_state="draft",
        review_period_months=review_months,
        next_review_date=date.today() + timedelta(days=30 * review_months),
        keywords=payload.keywords,
        tags=payload.tags,
    )
    db.add(doc)
    db.flush()
    version = DocumentVersion(
        document_id=doc.id,
        version_label="1.0",
        version_major=1,
        version_minor=0,
        lifecycle_state="draft",
        content_source="markdown",
        markdown_body=payload.markdown_body,
        created_by=ctx.user_id,
        processing_status="not_required" if payload.markdown_body else "pending",
        content_hash=_hash_text(payload.markdown_body),
    )
    db.add(version)
    db.flush()
    doc.latest_version_id = version.id
    if payload.markdown_body:
        try:
            index_version(db, version.id, commit=False)
        except Exception:
            version.processing_status = "failed"
            version.processing_error = "Indexing failed; the draft was still saved."
    write_audit(
        db,
        actor_user_id=ctx.user_id,
        action="document.create",
        entity_type="document",
        entity_id=ref,
        document_id=doc.id,
        document_version_id=version.id,
    )
    db.commit()
    return _load_visible(db, ref, ctx)


def add_version(db: Session, ctx: AccessContext, ref: str, payload: VersionCreate) -> Document:
    doc = _load_visible(db, ref, ctx)
    if not ctx.has("document.create") and doc.id not in ctx.owned_document_ids:
        raise HTTPException(status_code=403, detail="Cannot create a version of this document")
    latest = doc.latest_version
    if latest and latest.lifecycle_state in {"draft", "in_review", "revision_required"}:
        raise HTTPException(status_code=400, detail="A working version already exists")
    major = latest.version_major if latest else 1
    minor = latest.version_minor if latest else 0
    if payload.bump == "major":
        major += 1
        minor = 0
    else:
        minor += 1
    version = DocumentVersion(
        document_id=doc.id,
        version_label=f"{major}.{minor}",
        version_major=major,
        version_minor=minor,
        lifecycle_state="draft",
        content_source="markdown",
        markdown_body=payload.markdown_body or (latest.markdown_body if latest else None),
        change_description=payload.change_description,
        previous_version_id=latest.id if latest else None,
        created_by=ctx.user_id,
        processing_status="pending",
        content_hash=_hash_text(payload.markdown_body or (latest.markdown_body if latest else None)),
    )
    db.add(version)
    db.flush()
    doc.latest_version_id = version.id
    write_audit(
        db,
        actor_user_id=ctx.user_id,
        action="document.version_create",
        entity_type="document_version",
        entity_id=version.version_label,
        document_id=doc.id,
        document_version_id=version.id,
    )
    db.commit()
    return _load_visible(db, ref, ctx)


def set_markdown(db: Session, ctx: AccessContext, ref: str, label: str, body: str) -> Document:
    doc = _load_visible(db, ref, ctx)
    version = (
        db.query(DocumentVersion)
        .filter(DocumentVersion.document_id == doc.id, DocumentVersion.version_label == label)
        .first()
    )
    if not version:
        raise HTTPException(status_code=404, detail="Document not found")
    if version.lifecycle_state not in {"draft", "revision_required"}:
        raise HTTPException(status_code=400, detail="Only draft versions can be edited")
    version.markdown_body = body
    version.content_source = "markdown"
    version.content_hash = _hash_text(body)
    write_audit(
        db,
        actor_user_id=ctx.user_id,
        action="document.edit",
        entity_type="document_version",
        entity_id=label,
        document_id=doc.id,
        document_version_id=version.id,
    )
    index_version(db, version.id, commit=False)
    db.commit()
    return _load_visible(db, ref, ctx)


def _version(db: Session, doc: Document, label: str) -> DocumentVersion:
    version = (
        db.query(DocumentVersion)
        .options(joinedload(DocumentVersion.stored_file))
        .filter(DocumentVersion.document_id == doc.id, DocumentVersion.version_label == label)
        .first()
    )
    if not version:
        raise HTTPException(status_code=404, detail="Document not found")
    return version


def attach_file(db: Session, ctx: AccessContext, ref: str, label: str, upload: UploadFile) -> tuple[Document, dict]:
    doc = _load_visible(db, ref, ctx)
    version = _version(db, doc, label)
    if version.lifecycle_state not in {"draft", "revision_required"}:
        raise HTTPException(status_code=400, detail="Files can only be attached to a draft or returned version")
    data = upload.file.read()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.max_upload_size_mb} MB")
    mime = sniff_mime(data, upload.content_type, upload.filename)
    digest = hashlib.sha256(data).hexdigest()
    existing = (
        db.query(StoredFile)
        .filter(StoredFile.facility_id == doc.facility_id, StoredFile.sha256 == digest)
        .first()
    )
    used_by: list[str] = []
    duplicate = False
    if existing:
        duplicate = True
        used_by = [
            d.document_ref
            for d in db.query(Document)
            .join(DocumentVersion, DocumentVersion.document_id == Document.id)
            .filter(DocumentVersion.stored_file_id == existing.id, Document.is_deleted.is_(False))
            .all()
        ]
        stored = existing
    else:
        key = storage.write_bytes(doc.facility_id, digest, data)
        stored = StoredFile(
            facility_id=doc.facility_id,
            sha256=digest,
            byte_size=len(data),
            mime_type=mime,
            declared_mime_type=upload.content_type,
            original_filename=upload.filename,
            storage_key=key,
            scan_status="not_scanned",
            uploaded_by=ctx.user_id,
        )
        db.add(stored)
        db.flush()
    version.stored_file_id = stored.id
    version.content_source = "file"
    version.processing_status = "queued"
    write_audit(
        db,
        actor_user_id=ctx.user_id,
        action="document.upload",
        entity_type="document_version",
        entity_id=label,
        document_id=doc.id,
        document_version_id=version.id,
        context={"sha256": digest, "mime": mime, "duplicate": duplicate},
    )
    jobsvc.enqueue_pipeline(db, version.id)
    db.commit()
    return _load_visible(db, ref, ctx), {
        "duplicate": duplicate,
        "used_by": used_by,
        "original_filename": stored.original_filename,
        "mime_type": stored.mime_type,
    }


def processing_state(db: Session, ctx: AccessContext, ref: str, label: str) -> dict:
    doc = _load_visible(db, ref, ctx)
    version = _version(db, doc, label)
    stored = version.stored_file
    return {
        "status": version.processing_status,
        "error": version.processing_error,
        "retryable": version.processing_status in {"failed", "ocr_unavailable", "queued"},
        "has_file": bool(version.stored_file_id),
        "original_filename": stored.original_filename if stored else None,
        "mime_type": stored.mime_type if stored else None,
    }


def retry_processing(db: Session, ctx: AccessContext, ref: str, label: str) -> Document:
    doc = _load_visible(db, ref, ctx)
    version = _version(db, doc, label)
    owner = doc.owner_user_id == ctx.user_id or doc.author_user_id == ctx.user_id
    if not (ctx.has("processing.manage") or ctx.is_admin or owner or ctx.has("document.create")):
        raise HTTPException(status_code=403, detail="Missing permission")
    jobsvc.enqueue_pipeline(db, version.id)
    db.commit()
    return _load_visible(db, ref, ctx)


def detach_file(db: Session, ctx: AccessContext, ref: str, label: str) -> Document:
    doc = _load_visible(db, ref, ctx)
    version = _version(db, doc, label)
    owner = doc.owner_user_id == ctx.user_id or doc.author_user_id == ctx.user_id
    if not (ctx.is_admin or owner or ctx.has("processing.manage")):
        raise HTTPException(status_code=403, detail="Missing permission")
    if version.lifecycle_state == "effective" and not ctx.is_admin:
        raise HTTPException(status_code=400, detail="The effective file cannot be removed")
    version.stored_file_id = None
    version.processing_status = "not_required"
    version.processing_error = None
    write_audit(db, actor_user_id=ctx.user_id, action="document.file.remove", entity_type="document", entity_id=ref)
    db.commit()
    return _load_visible(db, ref, ctx)


def soft_delete(db: Session, ctx: AccessContext, ref: str) -> dict:
    doc = _load_visible(db, ref, ctx)
    owner = doc.owner_user_id == ctx.user_id or doc.author_user_id == ctx.user_id
    if not (ctx.is_admin or owner):
        raise HTTPException(status_code=403, detail="Missing permission")
    if doc.lifecycle_state == "effective" and not ctx.is_admin:
        raise HTTPException(status_code=400, detail="Ask an administrator to remove an effective document")
    doc.is_deleted = True
    write_audit(db, actor_user_id=ctx.user_id, action="document.delete", entity_type="document", entity_id=ref)
    db.commit()
    return {"ok": True}


def file_path(db: Session, ctx: AccessContext, ref: str, label: str | None) -> tuple[str, str, str]:
    doc = _load_visible(db, ref, ctx)
    if not ctx.has("document.download"):
        raise HTTPException(status_code=404, detail="Document not found")
    version = _version(db, doc, label) if label else (doc.current_version or doc.latest_version)
    if not version or not version.stored_file_id:
        raise HTTPException(status_code=404, detail="Document not found")
    stored = version.stored_file or db.query(StoredFile).filter(StoredFile.id == version.stored_file_id).first()
    if not stored:
        raise HTTPException(status_code=404, detail="Document not found")
    write_audit(
        db,
        actor_user_id=ctx.user_id,
        action="document.download",
        entity_type="stored_file",
        entity_id=stored.sha256,
        document_id=doc.id,
        document_version_id=version.id,
    )
    db.commit()
    path = storage.absolute_path(stored.storage_key)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Document not found")
    name = stored.original_filename or f"{ref}.bin"
    return str(path), name, stored.mime_type
