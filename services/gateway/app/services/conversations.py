"""Persisted chat history. In-memory session_memory is a hot cache; this is the source of truth."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session, joinedload

from app.models.conversation import Conversation, ConversationMessage
from app.services import session_memory as memory

_SKIP_TITLES = {"approve", "cancel", "yes", "no", "confirm", "proceed", "do it", "stop"}


def _title_from(text: str) -> str:
    clean = " ".join((text or "").strip().split())
    if not clean or clean.lower().strip("!.?") in _SKIP_TITLES:
        return ""
    if len(clean) > 52:
        return clean[:49].rstrip() + "…"
    return clean


def _as_date(dt: datetime | None) -> date:
    if not dt:
        return datetime.now(UTC).date()
    if dt.tzinfo:
        return dt.astimezone().date()
    return dt.date()


def _decode_meta(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def ensure_conversation(db: Session, *, user_id: int, conversation_id: str | None) -> Conversation:
    conv_id = conversation_id or str(uuid.uuid4())
    row = (
        db.query(Conversation)
        .filter(Conversation.id == conv_id, Conversation.user_id == user_id)
        .first()
    )
    if row:
        return row
    row = Conversation(id=conv_id, user_id=user_id, title="Conversation")
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def record_turn(
    db: Session,
    *,
    user_id: int,
    conversation_id: str | None,
    user_message: str,
    assistant_content: str,
    meta: dict[str, Any] | None = None,
) -> str:
    conv = ensure_conversation(db, user_id=user_id, conversation_id=conversation_id)
    title = _title_from(user_message)
    if title and (not conv.title or conv.title == "Conversation"):
        conv.title = title
    db.add(ConversationMessage(conversation_id=conv.id, role="user", content=user_message))
    db.add(
        ConversationMessage(
            conversation_id=conv.id,
            role="assistant",
            content=assistant_content or "",
            meta_json=json.dumps(meta) if meta else None,
        )
    )
    conv.updated_at = datetime.now(UTC)
    tool_used = (meta or {}).get("tool_used")
    if tool_used in {"list_app_users", "list_departments", "describe_ticketing_setup"}:
        conv.last_domain = "ticketing_org"
    elif tool_used in {
        "list_hms_staff",
        "list_hms_wards",
        "list_hms_doctors",
        "search_hms_patients",
        "list_hms_imported_claim_batches",
        "filter_hms_imported_claims",
        "summarize_hms_main_claims",
        "get_hms_claims_dashboard",
        "get_hms_facility",
        "get_hms_imported_claim_item",
        "list_workspace_claims",
        "edit_hms_imported_claim",
        "update_hms_imported_claim_item",
        "update_hms_imported_claim_item",
        "vet_hms_imported_claim_item",
        "flag_hms_imported_claim_item",
        "finalize_hms_imported_claim_item",
        "reopen_hms_imported_claim_item",
        "open_claims_workspace",
    }:
        conv.last_domain = "hms"
    elif tool_used in {
        "get_my_tickets",
        "search_tickets",
        "get_ticket",
        "get_ticket_statistics",
        "create_ticket",
        "assign_ticket",
        "resolve_ticket",
        "update_ticket_status",
        "add_comment",
    }:
        conv.last_domain = "ticketing"
    db.commit()
    return conv.id


def hydrate_memory(db: Session, user_id: int, conversation_id: str) -> None:
    if memory.get_messages(user_id, conversation_id):
        return
    conv = (
        db.query(Conversation)
        .options(joinedload(Conversation.messages))
        .filter(Conversation.id == conversation_id, Conversation.user_id == user_id)
        .first()
    )
    if not conv:
        return
    msgs = [
        {"role": m.role, "content": m.content}
        for m in conv.messages
        if m.role in {"user", "assistant"} and m.content
    ]
    memory.replace_messages(user_id, conversation_id, msgs[-24:])
    if conv.last_domain:
        memory.set_context(user_id, conversation_id, last_domain=conv.last_domain)
    elif conv.workspace_json:
        memory.set_context(user_id, conversation_id, last_domain="hms")


def grouped_for_user(db: Session, user_id: int) -> list[dict[str, Any]]:
    rows = (
        db.query(Conversation)
        .filter(Conversation.user_id == user_id)
        .order_by(Conversation.updated_at.desc())
        .limit(80)
        .all()
    )
    today = date.today()
    yesterday = today - timedelta(days=1)
    week = today - timedelta(days=7)
    buckets: dict[str, list[dict[str, Any]]] = {
        "Today": [],
        "Yesterday": [],
        "Previous 7 days": [],
        "Older": [],
    }
    for row in rows:
        item = {
            "id": row.id,
            "title": row.title or "Conversation",
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        }
        d = _as_date(row.updated_at)
        if d == today:
            buckets["Today"].append(item)
        elif d == yesterday:
            buckets["Yesterday"].append(item)
        elif d >= week:
            buckets["Previous 7 days"].append(item)
        else:
            buckets["Older"].append(item)
    return [{"label": label, "items": items} for label, items in buckets.items() if items]


def get_for_user(db: Session, user_id: int, conversation_id: str) -> Conversation | None:
    return (
        db.query(Conversation)
        .options(joinedload(Conversation.messages))
        .filter(Conversation.id == conversation_id, Conversation.user_id == user_id)
        .first()
    )


def serialize_message(msg: ConversationMessage) -> dict[str, Any]:
    meta = _decode_meta(msg.meta_json)
    return {
        "id": str(msg.id),
        "role": msg.role,
        "content": msg.content,
        "meta": meta.get("meta"),
        "actions": meta.get("actions") or [],
        "requires_confirmation": bool(meta.get("requires_confirmation")),
        "pending_action_id": meta.get("pending_action_id"),
        "pending_kind": meta.get("pending_kind"),
        "pending_label": meta.get("pending_label"),
        "created_at": msg.created_at.isoformat() if msg.created_at else None,
    }


def delete_for_user(db: Session, user_id: int, conversation_id: str) -> bool:
    row = (
        db.query(Conversation)
        .filter(Conversation.id == conversation_id, Conversation.user_id == user_id)
        .first()
    )
    if not row:
        return False
    db.delete(row)
    db.commit()
    return True
