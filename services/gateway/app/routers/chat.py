from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_permission
from app.models.identity import User
from app.schemas.api import ChatRequest, ChatResponse, PendingAction
from app.services import conversations
from app.services.orchestrator import handle_chat

router = APIRouter(prefix="/api/v1", tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ai.use")),
):
    auth = request.headers.get("Authorization", "")
    token = auth.replace("Bearer ", "").strip() if auth.lower().startswith("bearer ") else ""
    result = await handle_chat(
        db,
        user=user,
        message=payload.message,
        access_token=token,
        conversation_id=payload.conversation_id,
        confirm_action_id=payload.confirm_action_id,
        cancel_action_id=payload.cancel_action_id,
        focus_system=payload.focus_system,
    )
    pending = result.get("pending_action")
    conv_id = result.get("conversation_id") or payload.conversation_id
    assistant_text = result.get("content") or result.get("error") or ""
    if conv_id and assistant_text:
        conv_id = conversations.record_turn(
            db,
            user_id=user.id,
            conversation_id=conv_id,
            user_message=payload.message,
            assistant_content=assistant_text,
            meta={
                "meta": (
                    f"Source · {result['source_system']}"
                    + (f" · {result['tool_used']}" if result.get("tool_used") else "")
                    if result.get("source_system")
                    else None
                ),
                "actions": result.get("actions") or [],
                "requires_confirmation": bool(result.get("requires_confirmation")),
                "pending_action_id": (pending or {}).get("action_id") if pending else None,
                "pending_kind": (pending or {}).get("kind") if pending else None,
                "pending_label": (pending or {}).get("label") if pending else None,
                "tool_used": result.get("tool_used"),
            },
        )
    pending = result.get("pending_action")
    linked = result.get("linked_conversations") or []
    return ChatResponse(
        ok=bool(result.get("ok")),
        content=result.get("content"),
        error=result.get("error"),
        source_system=result.get("source_system"),
        tool_used=result.get("tool_used"),
        actions=result.get("actions") or [],
        conversation_id=conv_id,
        requires_confirmation=bool(result.get("requires_confirmation")),
        pending_action=PendingAction(**pending) if pending else None,
        model=result.get("model"),
        open_conversation_id=result.get("open_conversation_id"),
        linked_conversations=linked,
        parent_conversation_id=result.get("parent_conversation_id"),
    )


@router.get("/health")
async def api_health(user: User = Depends(get_current_user)):
    _ = user
    return {"ok": True, "service": "gateway"}
