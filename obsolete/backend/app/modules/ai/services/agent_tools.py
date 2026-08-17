"""MedCore AI agent tools — execute against live MedCore data with RBAC."""

from __future__ import annotations

import json
import re
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.deps import get_user_permissions
from app.modules.support.models.ticket import Ticket, TicketStatus
from app.shared.models.user import User


def _status_map(db: Session) -> dict[str, TicketStatus]:
    return {s.code: s for s in db.query(TicketStatus).all()}


def _open_codes() -> set[str]:
    return {"new", "acknowledged", "assigned", "in_progress", "pending", "reopened"}


def ticket_scope_query(db: Session, user: User):
    """Tickets the user is allowed to see."""
    perms = get_user_permissions(user)
    q = db.query(Ticket).options(
        joinedload(Ticket.status),
        joinedload(Ticket.priority),
        joinedload(Ticket.assigned_to),
        joinedload(Ticket.category),
    )
    if "ticket.view_all" in perms or "ticket.view_team" in perms:
        return q
    if "ticket.view_assigned" in perms:
        from sqlalchemy import or_

        return q.filter(or_(Ticket.assigned_to_id == user.id, Ticket.requester_id == user.id, Ticket.assigned_to_id.is_(None)))
    return q.filter(Ticket.requester_id == user.id)


def tool_ticket_counts(db: Session, user: User) -> dict[str, Any]:
    sm = _status_map(db)
    base = ticket_scope_query(db, user)
    by_status: dict[str, int] = {}
    for code, st in sm.items():
        by_status[code] = base.filter(Ticket.status_id == st.id).with_entities(func.count(Ticket.id)).scalar() or 0
    open_ids = [sm[c].id for c in _open_codes() if c in sm]
    open_count = base.filter(Ticket.status_id.in_(open_ids)).with_entities(func.count(Ticket.id)).scalar() or 0 if open_ids else 0
    closed = by_status.get("closed", 0)
    resolved = by_status.get("resolved", 0)
    pending = by_status.get("pending", 0)
    return {
        "open_total": open_count,
        "closed": closed,
        "resolved": resolved,
        "pending": pending,
        "by_status": by_status,
        "scope": "authorized tickets for current user",
    }


def tool_tickets_by_assignee(db: Session, user: User, assignee_query: str | None = None) -> dict[str, Any]:
    sm = _status_map(db)
    open_ids = [sm[c].id for c in _open_codes() if c in sm]
    base = ticket_scope_query(db, user).filter(Ticket.status_id.in_(open_ids)) if open_ids else ticket_scope_query(db, user)

    users = db.query(User).filter(User.is_active.is_(True)).all()
    target_ids: list[int] | None = None
    if assignee_query:
        q = assignee_query.strip().lower()
        matched = [u for u in users if q in u.full_name.lower() or q in u.username.lower() or q in u.email.lower()]
        if not matched:
            return {"assignees": [], "note": f"No staff matched '{assignee_query}'"}
        target_ids = [u.id for u in matched]

    rows = []
    staff = users if not target_ids else [u for u in users if u.id in target_ids]
    for u in staff:
        roles = {r.code for r in u.roles}
        if not roles.intersection({"technician", "support_lead", "admin"}) and not target_ids:
            continue
        n = base.filter(Ticket.assigned_to_id == u.id).with_entities(func.count(Ticket.id)).scalar() or 0
        if n == 0 and not target_ids:
            continue
        samples = (
            base.filter(Ticket.assigned_to_id == u.id)
            .order_by(Ticket.created_at.desc())
            .limit(5)
            .all()
        )
        rows.append(
            {
                "user_id": u.id,
                "name": u.full_name,
                "username": u.username,
                "open_assigned": n,
                "sample_tickets": [
                    {
                        "ticket_number": t.ticket_number,
                        "title": t.title,
                        "status": t.status.code if t.status else None,
                    }
                    for t in samples
                ],
            }
        )
    unassigned = base.filter(Ticket.assigned_to_id.is_(None)).with_entities(func.count(Ticket.id)).scalar() or 0
    return {"assignees": rows, "unassigned_open": unassigned}


def tool_search_tickets(db: Session, user: User, query: str, status: str | None = None, limit: int = 10) -> dict[str, Any]:
    from sqlalchemy import or_

    q = ticket_scope_query(db, user)
    if status:
        st = db.query(TicketStatus).filter(TicketStatus.code == status).first()
        if st:
            q = q.filter(Ticket.status_id == st.id)
    if query:
        like = f"%{query.strip()}%"
        q = q.filter(
            or_(
                Ticket.title.ilike(like),
                Ticket.description.ilike(like),
                Ticket.ticket_number.ilike(like),
                Ticket.requester_name.ilike(like),
            )
        )
    rows = q.order_by(Ticket.created_at.desc()).limit(limit).all()
    return {
        "count": len(rows),
        "tickets": [
            {
                "id": t.id,
                "ticket_number": t.ticket_number,
                "title": t.title,
                "status": t.status.code if t.status else None,
                "priority": t.priority.code if t.priority else None,
                "assigned_to": t.assigned_to.full_name if t.assigned_to else None,
                "requester_name": t.requester_name,
            }
            for t in rows
        ],
    }


TOOLS_SPEC = """
Available tools (use at most one per turn when live MedCore data is needed):

1) ticket_counts — open/closed/pending/resolved counts by status
   {"tool":"ticket_counts"}

2) tickets_by_assignee — open tickets grouped by technician (optional name filter)
   {"tool":"tickets_by_assignee","assignee":"tech1"}

3) search_tickets — find tickets by text and optional status
   {"tool":"search_tickets","query":"printer","status":"in_progress"}

If you need a tool, reply with ONLY a JSON object on a single line starting with TOOL_CALL:
TOOL_CALL: {"tool":"ticket_counts"}

If you do not need a tool, answer the user normally in plain language.
Never invent ticket numbers or counts — use tools for live data.
"""


def detect_tool_call(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    m = re.search(r"TOOL_CALL:\s*(\{.*\})", text, re.IGNORECASE | re.DOTALL)
    if not m:
        # sometimes model returns bare JSON
        m2 = re.search(r"^\s*(\{\s*\"tool\"\s*:.*\})\s*$", text.strip(), re.DOTALL)
        if not m2:
            return None
        raw = m2.group(1)
    else:
        raw = m.group(1)
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and data.get("tool"):
            return data
    except json.JSONDecodeError:
        return None
    return None


def execute_tool(db: Session, user: User, call: dict[str, Any]) -> dict[str, Any]:
    name = (call.get("tool") or "").strip()
    if name == "ticket_counts":
        return {"tool": name, "result": tool_ticket_counts(db, user)}
    if name == "tickets_by_assignee":
        return {"tool": name, "result": tool_tickets_by_assignee(db, user, call.get("assignee"))}
    if name == "search_tickets":
        return {
            "tool": name,
            "result": tool_search_tickets(
                db,
                user,
                query=str(call.get("query") or ""),
                status=call.get("status"),
                limit=int(call.get("limit") or 10),
            ),
        }
    return {"tool": name, "error": f"Unknown tool: {name}"}


def heuristic_tool_for_message(message: str) -> dict[str, Any] | None:
    """Reliable fallback when the model forgets TOOL_CALL format."""
    m = (message or "").lower()
    if any(k in m for k in ("how many", "number of", "count", "stats", "statistics", "dashboard")) and "ticket" in m:
        return {"tool": "ticket_counts"}
    if ("assigned to" in m or "assignee" in m or "workload" in m) and "ticket" in m:
        # try extract a name after "assigned to"
        am = re.search(r"assigned to\s+([a-zA-Z0-9 ._'-]{2,40})", m)
        assignee = am.group(1).strip() if am else None
        return {"tool": "tickets_by_assignee", "assignee": assignee}
    if any(k in m for k in ("find ticket", "search ticket", "list ticket", "show ticket", "open tickets")):
        status = None
        for code in ("new", "pending", "resolved", "closed", "in_progress", "assigned"):
            if code.replace("_", " ") in m or code in m:
                status = code
                break
        return {"tool": "search_tickets", "query": message[:80], "status": status}
    return None
