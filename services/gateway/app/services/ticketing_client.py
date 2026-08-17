"""Connector for the standalone Ticketing application.

MedCore AI tools are mapped onto Ticketing's own public REST API. The Ticketing app
keeps its database, its users, and its permission checks; every call here goes out
over HTTP with that user's Ticketing token.
"""

from __future__ import annotations

from typing import Any

import httpx

from app.services import runtime_config
from app.services import ticketing_session

_OPEN_STATUSES = {"new", "acknowledged", "assigned", "in_progress", "pending", "reopened"}

NOT_CONNECTED = {
    "ok": False,
    "error": (
        "Your Ticketing account is not connected in this session. "
        "Sign out and sign in again so MedCore AI can reach Ticketing on your behalf."
    ),
}


def _base() -> str:
    return runtime_config.system_url("ticketing")


def _api() -> str:
    return f"{_base()}/api/v1"


def _headers(user_id: int) -> dict[str, str] | None:
    token = ticketing_session.token(user_id)
    return {"Authorization": f"Bearer {token}"} if token else None


def _error(resp: httpx.Response) -> dict[str, Any]:
    try:
        data = resp.json()
    except Exception:
        data = {}
    detail = data.get("detail") if isinstance(data, dict) else None
    if isinstance(detail, list):
        detail = "; ".join(str(d.get("msg", d)) for d in detail)
    return {"ok": False, "error": detail or f"Ticketing returned HTTP {resp.status_code}"}


def _slim(ticket: dict[str, Any]) -> dict[str, Any]:
    """Trim the payload the model sees — large JSON slows generation badly."""
    return {
        "ticket_number": ticket.get("ticket_number"),
        "title": ticket.get("title"),
        "status": ticket.get("status_code") or ticket.get("status_name"),
        "priority": ticket.get("priority_code") or ticket.get("priority_name"),
        "category": ticket.get("category_name"),
        "requester": ticket.get("requester_name"),
        "assigned_to": ticket.get("assigned_to_name"),
        "is_overdue": ticket.get("is_overdue"),
        "created_at": str(ticket.get("created_at") or "")[:19],
    }


async def health() -> str:
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{_base()}/health")
            return "online" if r.status_code == 200 else "degraded"
    except Exception:
        return "offline"


async def _get(user_id: int, path: str, params: dict | None = None) -> dict[str, Any]:
    headers = _headers(user_id)
    if not headers:
        return NOT_CONNECTED
    async with httpx.AsyncClient(timeout=20.0) as client:
        r = await client.get(f"{_api()}{path}", params=params, headers=headers)
        if r.status_code >= 400:
            return _error(r)
        return {"ok": True, "result": r.json()}


async def _post(user_id: int, path: str, body: dict) -> dict[str, Any]:
    headers = _headers(user_id)
    if not headers:
        return NOT_CONNECTED
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.post(f"{_api()}{path}", json=body, headers=headers)
        if r.status_code >= 400:
            return _error(r)
        return {"ok": True, "result": r.json()}


async def _find_ticket(user_id: int, ticket_number: str) -> dict[str, Any]:
    out = await _get(user_id, "/tickets", {"ticket_number": ticket_number, "limit": 5})
    if not out.get("ok"):
        return out
    rows = out.get("result") or []
    exact = next(
        (t for t in rows if str(t.get("ticket_number", "")).lower() == ticket_number.lower()),
        rows[0] if rows else None,
    )
    if not exact:
        return {"ok": False, "error": f"No ticket found matching {ticket_number}."}
    return {"ok": True, "result": exact}


async def get_my_tickets(user_id: int, params: dict) -> dict[str, Any]:
    """Ticketing scopes this list by the user's own permissions."""
    query: dict[str, Any] = {"limit": min(int(params.get("limit") or 20), 50)}
    status = params.get("status")
    if status and status != "open":
        query["status"] = status
    out = await _get(user_id, "/tickets", query)
    if not out.get("ok"):
        return out
    rows = out.get("result") or []
    if status == "open":
        rows = [t for t in rows if (t.get("status_code") in _OPEN_STATUSES)]
    return {"ok": True, "result": {"tickets": [_slim(t) for t in rows], "count": len(rows)}}


async def search_tickets(user_id: int, params: dict) -> dict[str, Any]:
    query: dict[str, Any] = {"limit": min(int(params.get("limit") or 15), 50)}
    if params.get("query"):
        query["q"] = params["query"]
    status = params.get("status")
    if status and status != "open":
        query["status"] = status
    out = await _get(user_id, "/tickets", query)
    if not out.get("ok"):
        return out
    rows = out.get("result") or []
    if status == "open":
        rows = [t for t in rows if (t.get("status_code") in _OPEN_STATUSES)]
    return {"ok": True, "result": {"tickets": [_slim(t) for t in rows], "count": len(rows)}}


async def get_ticket(user_id: int, params: dict) -> dict[str, Any]:
    number = (params.get("ticket_number") or "").strip()
    if not number:
        return {"ok": False, "error": "A ticket number is required."}
    found = await _find_ticket(user_id, number)
    if not found.get("ok"):
        return found
    return {"ok": True, "result": _slim(found["result"])}


def _slim_user(user: dict[str, Any]) -> dict[str, Any]:
    roles = user.get("roles") or []
    role_names = [
        r.get("name") or r.get("code")
        for r in roles
        if isinstance(r, dict) and (r.get("name") or r.get("code"))
    ]
    return {
        "full_name": user.get("full_name"),
        "username": user.get("username"),
        "roles": role_names,
        "active": bool(user.get("is_active", True)),
    }


async def list_app_users(user_id: int, params: dict) -> dict[str, Any]:
    """People with Ticketing accounts — not ticket counts."""
    out = await _get(user_id, "/users")
    if not out.get("ok"):
        err = str(out.get("error") or "")
        if "403" in err or "permission" in err.lower() or "not have" in err.lower():
            return {
                "ok": False,
                "error": (
                    "Ticketing did not allow listing users. "
                    "That roster is visible to staff who can assign tickets or manage users."
                ),
            }
        return out
    rows = [u for u in (out.get("result") or []) if isinstance(u, dict)]
    people = [_slim_user(u) for u in rows]
    active = [p for p in people if p.get("active")]
    return {
        "ok": True,
        "result": {
            "kind": "people",
            "user_count": len(people),
            "active_count": len(active),
            "users": people,
            "note": "These are Ticketing application accounts (people). This is not a ticket count.",
        },
    }


async def list_departments(user_id: int, params: dict) -> dict[str, Any]:
    out = await _get(user_id, "/departments")
    if not out.get("ok"):
        return out
    rows = [d for d in (out.get("result") or []) if isinstance(d, dict)]
    depts = [
        {"name": d.get("name"), "code": d.get("code"), "active": bool(d.get("is_active", True))}
        for d in rows
    ]
    return {
        "ok": True,
        "result": {
            "kind": "departments",
            "department_count": len(depts),
            "departments": depts,
        },
    }


async def describe_ticketing_setup(user_id: int, params: dict) -> dict[str, Any]:
    cats = await _get(user_id, "/config/categories")
    prios = await _get(user_id, "/config/priorities")
    statuses = await _get(user_id, "/config/statuses")
    if not cats.get("ok"):
        return cats
    if not prios.get("ok"):
        return prios
    if not statuses.get("ok"):
        return statuses

    def _names(payload: dict, *keys: str) -> list[str]:
        rows = payload.get("result") or []
        names: list[str] = []
        for row in rows:
            if not isinstance(row, dict) or not row.get("is_active", True):
                continue
            label = next((row.get(k) for k in keys if row.get(k)), None)
            if label:
                names.append(str(label))
        return names

    return {
        "ok": True,
        "result": {
            "kind": "setup",
            "categories": _names(cats, "name", "code"),
            "priorities": _names(prios, "name", "code"),
            "statuses": _names(statuses, "name", "code"),
            "note": "This is Ticketing configuration, not ticket or user counts.",
        },
    }


async def get_ticket_statistics(user_id: int, params: dict) -> dict[str, Any]:
    """Counted from the user's own visible tickets, so scoping stays with Ticketing."""
    out = await _get(user_id, "/tickets", {"limit": 200})
    if not out.get("ok"):
        return out
    rows = out.get("result") or []
    by_status: dict[str, int] = {}
    for t in rows:
        code = t.get("status_code") or "unknown"
        by_status[code] = by_status.get(code, 0) + 1
    open_total = sum(v for k, v in by_status.items() if k in _OPEN_STATUSES)
    return {
        "ok": True,
        "result": {
            "scope": params.get("scope", "own"),
            "total": len(rows),
            "open_total": open_total,
            "resolved": by_status.get("resolved", 0),
            "closed": by_status.get("closed", 0),
            "overdue": sum(1 for t in rows if t.get("is_overdue")),
            "by_status": by_status,
        },
    }


async def _default_create_ids(user_id: int) -> tuple[int | None, int | None, str | None]:
    cats = await _get(user_id, "/config/categories")
    if not cats.get("ok"):
        return None, None, cats.get("error")
    prios = await _get(user_id, "/config/priorities")
    if not prios.get("ok"):
        return None, None, prios.get("error")

    categories = [c for c in (cats.get("result") or []) if c.get("is_active", True)]
    priorities = [p for p in (prios.get("result") or []) if p.get("is_active", True)]
    if not categories or not priorities:
        return None, None, "Ticketing has no active categories or priorities configured."

    category_id = categories[0]["id"]
    medium = next((p for p in priorities if str(p.get("code", "")).lower() in {"medium", "normal"}), None)
    priority_id = (medium or priorities[len(priorities) // 2])["id"]
    return category_id, priority_id, None


async def create_ticket(user_id: int, params: dict) -> dict[str, Any]:
    title = (params.get("title") or "").strip()
    if not title:
        return {"ok": False, "error": "A ticket title is required."}
    category_id, priority_id, err = await _default_create_ids(user_id)
    if err:
        return {"ok": False, "error": err}
    body = {
        "title": title[:200],
        "description": (params.get("description") or title)[:4000],
        "category_id": category_id,
        "priority_id": priority_id,
    }
    out = await _post(user_id, "/tickets", body)
    if not out.get("ok"):
        return out
    return {"ok": True, "result": _slim(out.get("result") or {})}


async def _find_user(user_id: int, name: str) -> dict[str, Any]:
    needle = (name or "").strip()
    if not needle:
        return {"ok": False, "error": "Say who to assign the ticket to."}
    if needle.lower() in {"me", "myself", "i"}:
        uid = ticketing_session.ticketing_user_id(user_id)
        session = ticketing_session.get(user_id) or {}
        if not uid:
            return {"ok": False, "error": "Your Ticketing account is not connected."}
        return {
            "ok": True,
            "result": {"id": uid, "full_name": session.get("full_name") or "you", "username": session.get("username")},
        }
    out = await _get(user_id, "/users")
    if not out.get("ok"):
        return out
    rows = out.get("result") or []
    low = needle.lower()
    exact = [
        u
        for u in rows
        if str(u.get("full_name") or "").lower() == low or str(u.get("username") or "").lower() == low
    ]
    if not exact:
        exact = [
            u
            for u in rows
            if low in str(u.get("full_name") or "").lower() or low in str(u.get("username") or "").lower()
        ]
    if len(exact) == 1:
        return {"ok": True, "result": exact[0]}
    if len(exact) > 1:
        names = ", ".join(f"{u.get('full_name')} (@{u.get('username')})" for u in exact[:8])
        return {"ok": False, "error": f"Several people match “{needle}”: {names}. Be more specific."}
    sample = ", ".join((u.get("full_name") or u.get("username") or "") for u in rows[:8] if u.get("full_name") or u.get("username"))
    return {
        "ok": False,
        "error": f"No Ticketing user matches “{needle}”." + (f" People on the roster include: {sample}." if sample else ""),
    }


async def assign_ticket(user_id: int, params: dict) -> dict[str, Any]:
    found = await _find_ticket(user_id, params.get("ticket_number") or "")
    if not found.get("ok"):
        return found
    ticket = found["result"]
    who = (params.get("assignee") or params.get("assigned_to_name") or "").strip()
    if params.get("assigned_to_id") and not who:
        assignee_id = params["assigned_to_id"]
        assignee_name = str(assignee_id)
    elif not who:
        return {"ok": False, "error": "Say who to assign this ticket to — a staff name, or 'me'."}
    else:
        person = await _find_user(user_id, who)
        if not person.get("ok"):
            return person
        profile = person.get("result") or {}
        assignee_id = profile.get("id")
        assignee_name = profile.get("full_name") or profile.get("username") or who
    if not assignee_id:
        return {"ok": False, "error": "Could not determine who to assign the ticket to."}
    out = await _post(user_id, f"/tickets/{ticket['id']}/assign", {"assigned_to_id": assignee_id})
    if not out.get("ok"):
        return out
    slim = _slim(out.get("result") or {})
    slim["assigned_to"] = slim.get("assigned_to") or assignee_name
    return {"ok": True, "result": slim}


async def resolve_ticket(user_id: int, params: dict) -> dict[str, Any]:
    found = await _find_ticket(user_id, params.get("ticket_number") or "")
    if not found.get("ok"):
        return found
    ticket = found["result"]
    note = (params.get("resolution_note") or "Resolved via MedCore AI.")[:2000]
    out = await _post(user_id, f"/tickets/{ticket['id']}/resolve", {"resolution_note": note})
    if not out.get("ok"):
        return out
    return {"ok": True, "result": _slim(out.get("result") or {})}


async def update_ticket_status(user_id: int, params: dict) -> dict[str, Any]:
    found = await _find_ticket(user_id, params.get("ticket_number") or "")
    if not found.get("ok"):
        return found
    ticket = found["result"]
    status = (params.get("status") or "").strip().lower().replace(" ", "_")
    if not status:
        return {"ok": False, "error": "A target status is required."}
    out = await _post(user_id, f"/tickets/{ticket['id']}/status", {"status_code": status})
    if not out.get("ok"):
        return out
    return {"ok": True, "result": _slim(out.get("result") or {})}


async def add_comment(user_id: int, params: dict) -> dict[str, Any]:
    found = await _find_ticket(user_id, params.get("ticket_number") or "")
    if not found.get("ok"):
        return found
    ticket = found["result"]
    body = (params.get("body") or "").strip()
    if not body:
        return {"ok": False, "error": "Comment text is required."}
    out = await _post(user_id, f"/tickets/{ticket['id']}/comments", {"body": body[:4000]})
    if not out.get("ok"):
        return out
    result = out.get("result") or {}
    return {
        "ok": True,
        "result": {
            "ticket_number": ticket.get("ticket_number"),
            "comment": result.get("body"),
            "author": result.get("author_name"),
        },
    }


_TOOLS = {
    "get_my_tickets": get_my_tickets,
    "search_tickets": search_tickets,
    "get_ticket": get_ticket,
    "get_ticket_statistics": get_ticket_statistics,
    "list_app_users": list_app_users,
    "list_departments": list_departments,
    "describe_ticketing_setup": describe_ticketing_setup,
    "create_ticket": create_ticket,
    "assign_ticket": assign_ticket,
    "resolve_ticket": resolve_ticket,
    "update_ticket_status": update_ticket_status,
    "add_comment": add_comment,
}


async def call_tool(tool: str, params: dict, *, user_id: int) -> dict[str, Any]:
    handler = _TOOLS.get(tool)
    if not handler:
        return {"ok": False, "error": f"Unknown Ticketing tool: {tool}"}
    try:
        return await handler(user_id, params or {})
    except httpx.HTTPError as exc:
        return {"ok": False, "error": f"Ticketing is unreachable ({exc.__class__.__name__})."}
