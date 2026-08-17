from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import AuthContext, get_auth
from app.services import ticket_service as svc

router = APIRouter(prefix="/connector", tags=["connector"])

MANIFEST = {
    "system_id": "ticketing",
    "name": "Hospital Ticketing",
    "status": "online",
    "capabilities": [
        {
            "name": "get_my_tickets",
            "description": "List tickets for the current user",
            "kind": "read",
            "required_permissions": ["ticketing.tickets.view_own", "ticketing.tickets.view_all"],
        },
        {
            "name": "get_ticket",
            "description": "Get a single ticket by id or number",
            "kind": "read",
            "required_permissions": ["ticketing.tickets.view_own", "ticketing.tickets.view_all"],
        },
        {
            "name": "search_tickets",
            "description": "Search tickets by text and optional status",
            "kind": "read",
            "required_permissions": ["ticketing.tickets.view_own", "ticketing.tickets.view_all"],
        },
        {
            "name": "get_ticket_statistics",
            "description": "Ticket counts by status (own or hospital scope)",
            "kind": "read",
            "required_permissions": ["ticketing.tickets.stats", "ticketing.tickets.view_all"],
        },
        {
            "name": "create_ticket",
            "description": "Create a support ticket",
            "kind": "write",
            "required_permissions": ["ticketing.tickets.create"],
        },
        {
            "name": "add_comment",
            "description": "Add a comment to a ticket",
            "kind": "write",
            "required_permissions": ["ticketing.tickets.update", "ticketing.tickets.create"],
        },
        {
            "name": "assign_ticket",
            "description": "Assign a ticket to a technician (defaults to current user)",
            "kind": "write",
            "required_permissions": ["ticketing.tickets.update"],
        },
        {
            "name": "resolve_ticket",
            "description": "Mark a ticket as resolved",
            "kind": "write",
            "required_permissions": ["ticketing.tickets.update"],
        },
        {
            "name": "update_ticket_status",
            "description": "Update ticket status (pending, in_progress, closed, reopened, etc.)",
            "kind": "write",
            "required_permissions": ["ticketing.tickets.update"],
        },
    ],
}


class ToolPayload(BaseModel):
    scope: str | None = "own"
    query: str | None = None
    limit: int | None = 20
    status: str | None = None
    ticket_id: int | None = None
    ticket_number: str | None = None
    title: str | None = None
    description: str | None = None
    body: str | None = None
    note: str | None = None
    is_internal: bool = False
    department_id: int | None = None
    category_id: int | None = None
    priority_id: int | None = None
    assignee_user_id: int | None = None
    status_code: str | None = None


@router.get("/manifest")
def manifest():
    settings = get_settings()
    data = dict(MANIFEST)
    data["base_url"] = settings.public_base_url
    return data


@router.post("/tools/{tool_name}")
def execute_tool(
    tool_name: str,
    payload: ToolPayload,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(get_auth),
):
    try:
        if tool_name == "get_my_tickets":
            tickets = svc.get_my_tickets(db, auth, limit=payload.limit or 20, status=payload.status)
            return {"ok": True, "result": {"tickets": tickets, "count": len(tickets)}}

        if tool_name == "search_tickets":
            tickets = svc.search_tickets(
                db,
                auth,
                query=payload.query or "",
                limit=payload.limit or 15,
                status=payload.status,
            )
            return {"ok": True, "result": {"tickets": tickets, "count": len(tickets)}}

        if tool_name == "get_ticket":
            ticket = svc.get_ticket(db, auth, ticket_id=payload.ticket_id, ticket_number=payload.ticket_number)
            return {"ok": True, "result": ticket}

        if tool_name == "get_ticket_statistics":
            stats = svc.get_ticket_statistics(db, auth, scope=payload.scope or "own")
            return {"ok": True, "result": stats}

        if tool_name == "create_ticket":
            if not payload.title or not payload.description:
                raise HTTPException(status_code=400, detail="title and description are required")
            ticket, pin = svc.create_ticket(
                db,
                title=payload.title,
                description=payload.description,
                requester_name=auth.full_name,
                department_id=payload.department_id,
                category_id=payload.category_id,
                priority_id=payload.priority_id,
                requester_user_id=auth.user_id,
                with_pin=True,
            )
            data = svc.serialize_ticket(ticket)
            data["access_pin"] = pin
            return {"ok": True, "result": data}

        if tool_name == "add_comment":
            if not payload.ticket_id or not payload.body:
                raise HTTPException(status_code=400, detail="ticket_id and body are required")
            result = svc.add_comment(db, auth, payload.ticket_id, payload.body, payload.is_internal)
            return {"ok": True, "result": result}

        if tool_name == "assign_ticket":
            data = svc.assign_ticket(
                db,
                auth,
                ticket_id=payload.ticket_id,
                ticket_number=payload.ticket_number,
                assignee_user_id=payload.assignee_user_id,
            )
            return {"ok": True, "result": data}

        if tool_name == "resolve_ticket":
            data = svc.update_ticket_status(
                db,
                auth,
                status_code="resolved",
                ticket_id=payload.ticket_id,
                ticket_number=payload.ticket_number,
                note=payload.note or "Resolved via MedCore AI",
            )
            return {"ok": True, "result": data}

        if tool_name == "update_ticket_status":
            code = payload.status_code or payload.status
            if not code:
                raise HTTPException(status_code=400, detail="status_code is required")
            data = svc.update_ticket_status(
                db,
                auth,
                status_code=code,
                ticket_id=payload.ticket_id,
                ticket_number=payload.ticket_number,
                note=payload.note,
            )
            return {"ok": True, "result": data}

        raise HTTPException(status_code=404, detail=f"Unknown tool: {tool_name}")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
