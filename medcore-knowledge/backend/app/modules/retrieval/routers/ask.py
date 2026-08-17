from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AccessContext, get_access_context, require_permission
from app.modules.retrieval.schemas.ask import AskOut, AskStatusOut, BrainUpdate
from app.modules.retrieval.services import ask as ask_svc
from app.modules.retrieval.services import embed, llm
from app.modules.retrieval.services.vectors import get_vector_index
from app.shared.models.user import User
from app.shared.services import runtime
from app.shared.services.audit import write_audit

router = APIRouter(tags=["ask"])


def _brain_out() -> AskStatusOut:
    data = llm.status()
    data["semantic"] = get_vector_index().has_vectors() and embed.model_available()
    data["llm"] = data.get("online", False)
    return AskStatusOut(**data)


@router.get("/ask/status", response_model=AskStatusOut)
def ask_status(_: User = Depends(require_permission("ai.ask"))):
    return _brain_out()


@router.get("/ask/brain", response_model=AskStatusOut)
def ask_brain(_: User = Depends(require_permission("ai.ask"))):
    return _brain_out()


@router.patch("/ask/brain", response_model=AskStatusOut)
def save_brain(
    payload: BrainUpdate,
    db: Session = Depends(get_db),
    current: User = Depends(require_permission("org.manage")),
):
    if payload.base_url:
        runtime.persist(db, "ollama_base_url", payload.base_url.strip())
    if payload.model:
        runtime.persist(db, "ollama_model", payload.model.strip())
    write_audit(db, actor_user_id=current.id, action="brain.update", entity_type="setting", entity_id="ollama")
    db.commit()
    return _brain_out()


@router.post("/ask/brain/preload")
def warm_brain(_: User = Depends(require_permission("org.manage"))):
    return llm.preload()


@router.post("/ask", response_model=AskOut)
async def ask_knowledge(
    q: str = Form(""),
    event_id: str | None = Form(None),
    template: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("ai.ask")),
):
    parsed_event = None
    if event_id not in (None, "", "null"):
        try:
            parsed_event = int(event_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid event")
    template_bytes = None
    template_name = None
    template_mime = None
    if template is not None and template.filename:
        template_bytes = await template.read()
        if len(template_bytes) > 10 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Template exceeds 10 MB")
        template_name = template.filename
        template_mime = template.content_type
    return ask_svc.ask(
        db,
        ctx,
        q=q,
        event_id=parsed_event,
        template_bytes=template_bytes or None,
        template_name=template_name,
        template_mime=template_mime,
    )


@router.get("/ask/exports/{export_id}")
def download_export(
    export_id: str,
    format: str = "docx",
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("ai.ask")),
):
    try:
        path, name, mime = ask_svc.export_path(ctx.user_id, export_id, format)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Export not found")
    return FileResponse(path, media_type=mime, filename=name)
