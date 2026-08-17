from __future__ import annotations

import httpx
from sqlalchemy.orm import Session

from app.models.identity import AuditLog, ConnectedSystem
from app.services import hms_client
from app.services import knowledge_client
from app.services import runtime_config
from app.services import ticketing_client
from app.services.ai_tools import HMS_TOOLS, KNOWLEDGE_TOOLS


async def probe_url(base_url: str, path: str = "/health") -> str:
    if not (base_url or "").strip():
        return "planned"
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{base_url.rstrip('/')}{path}")
            if r.status_code < 400:
                return "online"
            return "degraded"
    except Exception:
        return "offline"


async def probe_ticketing_health() -> str:
    return await ticketing_client.health()


async def probe_hms_health() -> str:
    return await hms_client.health()


async def probe_knowledge_health() -> str:
    return await knowledge_client.health()


async def probe_system(system_id: str) -> str:
    if system_id == "ticketing":
        return await ticketing_client.health()
    if system_id == "hms":
        return await hms_client.health()
    if system_id == "knowledge":
        return await knowledge_client.health()
    meta = runtime_config.SYSTEM_CATALOG.get(system_id) or {}
    url = runtime_config.system_url(system_id)
    return await probe_url(url, meta.get("health_path") or "/health")


async def call_ticketing_tool(tool: str, payload: dict, user_id: int) -> dict:
    """Every call goes through the Ticketing app's own API with that user's token."""
    return await ticketing_client.call_tool(tool, payload, user_id=user_id)


async def call_hms_tool(tool: str, payload: dict, user_id: int) -> dict:
    """Every call goes through the HMS app's own API with that user's token."""
    return await hms_client.call_tool(tool, payload, user_id=user_id)


async def call_knowledge_tool(tool: str, payload: dict, user_id: int) -> dict:
    """Every call goes through Knowledge's own API with that user's token."""
    return await knowledge_client.call_tool(tool, payload, user_id=user_id)


async def call_app_tool(tool: str, payload: dict, user_id: int) -> dict:
    if tool in HMS_TOOLS:
        return await call_hms_tool(tool, payload, user_id)
    if tool in KNOWLEDGE_TOOLS:
        return await call_knowledge_tool(tool, payload, user_id)
    return await call_ticketing_tool(tool, payload, user_id)


def write_audit(
    db: Session,
    *,
    user_id: int | None,
    request: str | None,
    tool: str | None,
    system_id: str | None,
    status: str,
    detail: str | None = None,
) -> None:
    db.add(
        AuditLog(
            user_id=user_id,
            request=(request or "")[:500] or None,
            tool=tool,
            system_id=system_id,
            status=status,
            detail=(detail or "")[:1000] or None,
        )
    )
    db.commit()


def sync_system_status(db: Session, system_id: str, status: str) -> None:
    row = db.query(ConnectedSystem).filter(ConnectedSystem.system_id == system_id).first()
    if row:
        row.status = status
        db.commit()


def sync_ticketing_status(db: Session, status: str) -> None:
    sync_system_status(db, "ticketing", status)
