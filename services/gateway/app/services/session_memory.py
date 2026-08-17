"""In-memory conversation context + pending write confirmations (Phase 1)."""

from __future__ import annotations

import secrets
import time
from typing import Any

# (user_id, conversation_id) -> conversation context
_CONTEXT: dict[tuple[int, str], dict[str, Any]] = {}
# action_id -> pending write
_PENDING: dict[str, dict[str, Any]] = {}


def _key(user_id: int, conversation_id: str) -> tuple[int, str]:
    return (user_id, conversation_id)


def get_context(user_id: int, conversation_id: str) -> dict[str, Any]:
    return dict(_CONTEXT.get(_key(user_id, conversation_id)) or {})


def set_context(user_id: int, conversation_id: str, **kwargs: Any) -> None:
    ctx = _CONTEXT.setdefault(_key(user_id, conversation_id), {})
    ctx.update(kwargs)
    ctx["updated_at"] = time.time()


def get_messages(user_id: int, conversation_id: str) -> list[dict[str, Any]]:
    return list((_CONTEXT.get(_key(user_id, conversation_id)) or {}).get("messages") or [])


def replace_messages(user_id: int, conversation_id: str, msgs: list[dict[str, Any]], keep: int = 24) -> None:
    ctx = _CONTEXT.setdefault(_key(user_id, conversation_id), {})
    ctx["messages"] = list(msgs)[-keep:]
    ctx["updated_at"] = time.time()


def append_messages(
    user_id: int,
    conversation_id: str,
    *msgs: dict[str, Any],
    keep: int = 24,
) -> None:
    ctx = _CONTEXT.setdefault(_key(user_id, conversation_id), {})
    history = list(ctx.get("messages") or [])
    history.extend(msgs)
    ctx["messages"] = history[-keep:]
    ctx["updated_at"] = time.time()


def remember_tickets(
    user_id: int,
    conversation_id: str,
    tickets: list[dict],
    scope_note: str | None = None,
) -> None:
    set_context(
        user_id,
        conversation_id,
        last_tickets=tickets,
        last_ticket_numbers=[t.get("ticket_number") for t in tickets if t.get("ticket_number")],
        last_ticket=tickets[0] if tickets else None,
        scope_note=scope_note,
        last_domain="ticketing",
    )


def remember_ticket(user_id: int, conversation_id: str, ticket: dict) -> None:
    set_context(
        user_id,
        conversation_id,
        last_ticket=ticket,
        last_ticket_numbers=[ticket.get("ticket_number")],
        last_domain="ticketing",
    )


def create_pending(
    *,
    user_id: int,
    conversation_id: str,
    tool: str,
    params: dict[str, Any],
    summary: str,
    kind: str = "write",
) -> dict[str, Any]:
    action_id = secrets.token_urlsafe(8)
    payload = {
        "action_id": action_id,
        "user_id": user_id,
        "conversation_id": conversation_id,
        "tool": tool,
        "params": params,
        "summary": summary,
        "kind": kind,
        "created_at": time.time(),
    }
    _PENDING[action_id] = payload
    set_context(user_id, conversation_id, pending_action_id=action_id)
    return payload


def pop_pending(action_id: str, user_id: int) -> dict[str, Any] | None:
    item = _PENDING.get(action_id)
    if not item or item.get("user_id") != user_id:
        return None
    _PENDING.pop(action_id, None)
    conv_id = item.get("conversation_id") or ""
    ctx = _CONTEXT.get(_key(user_id, conv_id)) or {}
    if ctx.get("pending_action_id") == action_id:
        ctx.pop("pending_action_id", None)
    return item


def cancel_pending(action_id: str, user_id: int) -> bool:
    return pop_pending(action_id, user_id) is not None


def drop_pending_for_conversation(user_id: int, conversation_id: str) -> None:
    ctx = _CONTEXT.get(_key(user_id, conversation_id)) or {}
    action_id = ctx.get("pending_action_id")
    if action_id:
        pop_pending(action_id, user_id)
