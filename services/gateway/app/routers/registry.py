from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_permission
from app.models.identity import ConnectedSystem, User
from app.schemas.api import BrainOut, BrainUpdate, SystemOut, SystemUpdate
from app.services import connector_client as connectors
from app.services import ollama_client
from app.services import runtime_config

router = APIRouter(prefix="/api/v1/registry", tags=["registry"])

_GPU_HINT_CPU = (
    "Ollama is running on CPU. After a reboot, check Device Manager: if the GTX 1060 "
    "is healthy, CUDA is fastest (set OLLAMA_VULKAN=0). If it still shows error 47, "
    "the Intel iGPU is used via Vulkan — run scripts/setup-ollama-windows.ps1 once "
    "so those settings survive login."
)
_GPU_HINT_GPU = (
    "Ollama loaded the model on a GPU. Keep Ollama in Windows Startup apps so this "
    "comes back after reboot. If the 1060 detaches again, the same script falls back "
    "to the Intel iGPU (Vulkan)."
)
_REBOOT_STEPS = [
    "Install Ollama from ollama.com if it is not already installed (it registers as a Windows startup app).",
    "Run scripts/setup-ollama-windows.ps1 once — it writes user environment variables that survive reboot.",
    "If the GTX 1060 is listed in Device Manager without error 47: the script prefers CUDA (OLLAMA_VULKAN=0).",
    "If the 1060 shows error 47 or is missing: the script enables Vulkan so the Intel iGPU can run llama3.2.",
    "Quit Ollama from the system tray, then start it from the Start menu so it picks up the new variables.",
    "Confirm with `ollama ps` — PROCESSOR should say GPU (or mixed), not 100% CPU.",
]


def _system_out(row: ConnectedSystem) -> SystemOut:
    meta = runtime_config.SYSTEM_CATALOG.get(row.system_id) or {}
    url = runtime_config.system_url(row.system_id) or row.base_url or ""
    return SystemOut(
        system_id=row.system_id,
        name=row.name,
        short=row.short_name or row.name,
        status=row.status,
        description=row.description,
        accent=row.accent,
        capabilities=list(meta.get("capabilities") or []),
        base_url=url or None,
        placeholder=meta.get("placeholder"),
        hint=meta.get("hint"),
        connector_ready=bool(meta.get("connector_ready")),
    )


async def _brain_payload() -> BrainOut:
    data = await ollama_client.status()
    processor = data.get("processor") or "offline"
    gpu_hint = _GPU_HINT_CPU if "CPU" in processor or processor in {"offline", "idle"} else _GPU_HINT_GPU
    if processor == "idle":
        gpu_hint = (
            "Ollama is online but no model is loaded yet. The gateway preloads on startup; "
            "send a chat message or click Warm model. Then check PROCESSOR again."
        )
    return BrainOut(
        **data,
        gpu_hint=gpu_hint,
        reboot_steps=_REBOOT_STEPS,
    )


@router.get("/systems", response_model=list[SystemOut])
async def list_systems(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _ = user
    rows = db.query(ConnectedSystem).order_by(ConnectedSystem.id.asc()).all()
    for row in rows:
        status = await connectors.probe_system(row.system_id)
        if row.status != status:
            row.status = status
    db.commit()
    return [_system_out(row) for row in rows]


@router.patch("/systems/{system_id}", response_model=SystemOut)
async def update_system(
    system_id: str,
    payload: SystemUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("admin.manage")),
):
    row = db.query(ConnectedSystem).filter(ConnectedSystem.system_id == system_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Unknown system")
    try:
        url = runtime_config.normalize_http_url(payload.base_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    row.base_url = url
    runtime_config.set_system_url(system_id, url)
    row.status = await connectors.probe_system(system_id)
    db.commit()
    db.refresh(row)
    return _system_out(row)


@router.post("/systems/{system_id}/probe", response_model=SystemOut)
async def probe_system(
    system_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    row = db.query(ConnectedSystem).filter(ConnectedSystem.system_id == system_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Unknown system")
    _ = user
    row.status = await connectors.probe_system(system_id)
    db.commit()
    db.refresh(row)
    return _system_out(row)


@router.get("/brain", response_model=BrainOut)
async def get_brain(user: User = Depends(get_current_user)):
    _ = user
    return await _brain_payload()


@router.patch("/brain", response_model=BrainOut)
async def update_brain(
    payload: BrainUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("admin.manage")),
):
    if payload.base_url is not None:
        try:
            url = runtime_config.normalize_http_url(payload.base_url) or "http://127.0.0.1:11434"
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        runtime_config.persist_setting(db, "ollama_base_url", url)
    if payload.model is not None:
        model = payload.model.strip()
        if not model:
            raise HTTPException(status_code=400, detail="A model name is required")
        runtime_config.persist_setting(db, "ollama_model", model)
    return await _brain_payload()


@router.post("/brain/preload")
async def preload_brain(_: User = Depends(require_permission("admin.manage"))):
    ok = await ollama_client.preload()
    data = await ollama_client.status()
    return {"ok": ok, **data}