from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AccessContext, get_access_context, require_permission
from app.modules.governance.routers.documents import _detail
from app.modules.governance.schemas.document import DocumentDetailOut
from app.modules.workflow.schemas.workflow import CommentBody, InboxItemOut, MyWorkOut, PublishBody
from app.modules.workflow.services import engine
from app.shared.models.user import User

router = APIRouter(tags=["workflow"])


def _with_workflow(db, ctx, doc) -> DocumentDetailOut:
    out = _detail(doc)
    version = doc.latest_version or doc.current_version
    try:
        out.workflow = engine.workflow_payload(db, ctx, doc, version)
    except Exception:
        out.workflow = None
    return out


@router.get("/me/work", response_model=MyWorkOut)
def my_work(
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    return engine.my_work(db, ctx)


@router.get("/workflow/inbox", response_model=list[InboxItemOut])
def workflow_inbox(
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    return engine.inbox(db, ctx)


@router.post("/documents/{ref}/versions/{label}/submit", response_model=DocumentDetailOut)
def submit_version(
    ref: str,
    label: str,
    payload: CommentBody,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.submit")),
):
    doc = engine.submit(db, ctx, ref, label, payload.change_description or payload.comment)
    return _with_workflow(db, ctx, doc)


@router.post("/documents/{ref}/versions/{label}/publish", response_model=DocumentDetailOut)
def publish_version(
    ref: str,
    label: str,
    payload: PublishBody,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.publish")),
):
    doc = engine.publish(db, ctx, ref, label, payload.effective_date)
    return _with_workflow(db, ctx, doc)


@router.post("/workflow/stages/{stage_id}/approve", response_model=DocumentDetailOut)
def approve_stage(
    stage_id: int,
    payload: CommentBody,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    doc = engine.act_on_stage(db, ctx, stage_id, "approve", payload.comment)
    return _with_workflow(db, ctx, doc)


@router.post("/workflow/stages/{stage_id}/reject", response_model=DocumentDetailOut)
def reject_stage(
    stage_id: int,
    payload: CommentBody,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    doc = engine.act_on_stage(db, ctx, stage_id, "reject", payload.comment)
    return _with_workflow(db, ctx, doc)


@router.post("/workflow/stages/{stage_id}/request-revision", response_model=DocumentDetailOut)
def request_revision(
    stage_id: int,
    payload: CommentBody,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    doc = engine.act_on_stage(db, ctx, stage_id, "request_revision", payload.comment)
    return _with_workflow(db, ctx, doc)
