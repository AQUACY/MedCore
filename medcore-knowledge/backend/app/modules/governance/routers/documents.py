from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AccessContext, get_access_context, require_permission
from app.modules.governance.schemas.document import (
    DocumentCreate,
    DocumentDetailOut,
    DocumentListOut,
    MarkdownBody,
    VersionCreate,
    VersionOut,
)
from app.modules.governance.services import documents as svc
from app.modules.retrieval.schemas.search import ProcessingOut, RetryIn
from app.modules.retrieval.services.worker import process_one
from app.modules.workflow.services import engine as workflow_engine
from app.shared.models.user import User

router = APIRouter(prefix="/documents", tags=["documents"])


def _list_item(doc) -> DocumentListOut:
    version = doc.current_version or doc.latest_version
    return DocumentListOut(
        document_ref=doc.document_ref,
        title=doc.title,
        document_type=doc.document_type.code if doc.document_type else "",
        department=doc.department.name if doc.department else "",
        classification=doc.classification.code if doc.classification else "",
        lifecycle_state=doc.lifecycle_state,
        version=version.version_label if version else None,
        effective_date=version.effective_date if version else None,
        next_review_date=doc.next_review_date,
        owner_name=doc.owner.full_name if doc.owner else None,
    )


def _detail(doc) -> DocumentDetailOut:
    current = doc.current_version
    latest = doc.latest_version
    shown = current or latest
    return DocumentDetailOut(
        document_ref=doc.document_ref,
        title=doc.title,
        subtitle=doc.subtitle,
        description=doc.description,
        document_type=doc.document_type.code if doc.document_type else "",
        department=doc.department.name if doc.department else "",
        department_code=doc.department.code if doc.department else "",
        facility_prefix=doc.facility.document_prefix if doc.facility else "",
        classification=doc.classification.code if doc.classification else "",
        visibility_scope=getattr(doc, "visibility_scope", None) or "hospital",
        lifecycle_state=doc.lifecycle_state,
        owner_name=doc.owner.full_name if doc.owner else None,
        author_name=doc.author.full_name if doc.author else None,
        review_period_months=doc.review_period_months,
        next_review_date=doc.next_review_date,
        keywords=doc.keywords,
        tags=doc.tags,
        current_version=VersionOut.model_validate(current) if current else None,
        latest_version=VersionOut.model_validate(latest) if latest else None,
        markdown_body=shown.markdown_body if shown else None,
        sample_disclaimer="SAMPLE" in (doc.tags or "").upper() or "sample" in (doc.keywords or "").lower(),
        workflow=None,
        has_file=bool(shown and shown.stored_file_id),
        original_filename=(shown.stored_file.original_filename if shown and shown.stored_file else None),
        mime_type=(shown.stored_file.mime_type if shown and shown.stored_file else None),
    )


@router.get("", response_model=list[DocumentListOut])
def list_documents(
    q: str | None = None,
    department_id: int | None = None,
    type: str | None = Query(default=None, alias="type"),
    status: str | None = "effective",
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    return [_list_item(d) for d in svc.list_documents(db, ctx, q=q, department_id=department_id, type_code=type, status=status)]


@router.post("", response_model=DocumentDetailOut, status_code=201)
def create_document(
    payload: DocumentCreate,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.create")),
):
    return _detail(svc.create_document(db, ctx, payload))


@router.get("/{ref}", response_model=DocumentDetailOut)
def get_document(
    ref: str,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    doc = svc._load_visible(db, ref, ctx)
    out = _detail(doc)
    version = doc.latest_version or doc.current_version
    try:
        out.workflow = workflow_engine.workflow_payload(db, ctx, doc, version)
    except Exception:
        out.workflow = None
    return out


@router.post("/{ref}/versions", response_model=DocumentDetailOut, status_code=201)
def create_version(
    ref: str,
    payload: VersionCreate,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.create")),
):
    return _detail(svc.add_version(db, ctx, ref, payload))


@router.put("/{ref}/versions/{label}/markdown", response_model=DocumentDetailOut)
def put_markdown(
    ref: str,
    label: str,
    payload: MarkdownBody,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.create")),
):
    return _detail(svc.set_markdown(db, ctx, ref, label, payload.body))


@router.post("/{ref}/versions/{label}/file", response_model=DocumentDetailOut)
async def upload_file(
    ref: str,
    label: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.create")),
):
    doc, extra = svc.attach_file(db, ctx, ref, label, file)
    try:
        process_one()
    except Exception:
        pass
    out = _detail(svc._load_visible(db, ref, ctx))
    try:
        out.workflow = workflow_engine.workflow_payload(db, ctx, doc, doc.latest_version)
    except Exception:
        out.workflow = None
    if extra.get("duplicate"):
        out.description = out.description or "This file appears to already exist"
    return out


@router.get("/{ref}/versions/{label}/processing", response_model=ProcessingOut)
def processing(
    ref: str,
    label: str,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    return svc.processing_state(db, ctx, ref, label)


@router.post("/{ref}/versions/{label}/processing/retry", response_model=DocumentDetailOut)
def retry_processing(
    ref: str,
    label: str,
    payload: RetryIn,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.create")),
):
    _ = payload
    doc = svc.retry_processing(db, ctx, ref, label)
    try:
        process_one()
    except Exception:
        pass
    return _detail(svc._load_visible(db, ref, ctx))


@router.get("/{ref}/file")
def download_current(
    ref: str,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    path, name, mime = svc.file_path(db, ctx, ref, None)
    return FileResponse(path, media_type=mime, filename=name)


@router.get("/{ref}/versions/{label}/file")
def download_version(
    ref: str,
    label: str,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    path, name, mime = svc.file_path(db, ctx, ref, label)
    return FileResponse(path, media_type=mime, filename=name)


@router.delete("/{ref}/versions/{label}/file")
def remove_file(
    ref: str,
    label: str,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    return _detail(svc.detach_file(db, ctx, ref, label))


@router.delete("/{ref}")
def delete_document(
    ref: str,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    return svc.soft_delete(db, ctx, ref)
