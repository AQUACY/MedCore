from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AuthContext, require_perm
from app.services import ticket_service as svc

router = APIRouter(prefix="/api/v1/tickets", tags=["tickets"])


class TicketCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=5)
    department_id: int | None = None
    category_id: int | None = None
    priority_id: int | None = None


class CommentCreate(BaseModel):
    body: str = Field(min_length=1)
    is_internal: bool = False


@router.get("/mine")
def my_tickets(
    limit: int = 20,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_perm("ticketing.tickets.view_own", "ticketing.tickets.view_all")),
):
    return {"tickets": svc.get_my_tickets(db, auth, limit=limit)}


@router.get("/stats")
def stats(
    scope: str = "own",
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_perm("ticketing.tickets.stats", "ticketing.tickets.view_all", "ticketing.tickets.view_own")),
):
    return svc.get_ticket_statistics(db, auth, scope=scope)


@router.get("/search")
def search(
    q: str = "",
    limit: int = 15,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_perm("ticketing.tickets.view_own", "ticketing.tickets.view_all")),
):
    return {"tickets": svc.search_tickets(db, auth, query=q, limit=limit)}


@router.post("")
def create_ticket(
    payload: TicketCreate,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_perm("ticketing.tickets.create")),
):
    ticket, _ = svc.create_ticket(
        db,
        title=payload.title,
        description=payload.description,
        requester_name=auth.full_name,
        department_id=payload.department_id,
        category_id=payload.category_id,
        priority_id=payload.priority_id,
        requester_user_id=auth.user_id,
        with_pin=False,
    )
    return svc.serialize_ticket(ticket)


@router.get("/{ticket_id}")
def get_one(
    ticket_id: int,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_perm("ticketing.tickets.view_own", "ticketing.tickets.view_all")),
):
    return svc.get_ticket(db, auth, ticket_id=ticket_id)


@router.post("/{ticket_id}/comments")
def comment(
    ticket_id: int,
    payload: CommentCreate,
    db: Session = Depends(get_db),
    auth: AuthContext = Depends(require_perm("ticketing.tickets.update", "ticketing.tickets.create")),
):
    return svc.add_comment(db, auth, ticket_id, payload.body, payload.is_internal)
