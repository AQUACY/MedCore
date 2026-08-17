from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.support.models.ticket import Category, Priority, Subcategory
from app.modules.support.schemas.ticket import (
    CategoryOut,
    PriorityOut,
    PublicTicketAction,
    PublicTicketComment,
    PublicTicketCreate,
    PublicTicketCreatedOut,
    PublicTicketLookup,
    SubcategoryOut,
    TicketCommentOut,
    TicketDetailOut,
    TicketOut,
)
from app.modules.support.services import public_ticket_service as public_svc
from app.modules.support.services.ticket_service import serialize_ticket
from app.shared.models import Department, Location
from app.shared.schemas.organization import DepartmentOut, LocationOut

public_router = APIRouter(prefix="/public", tags=["public"])


@public_router.get("/categories", response_model=list[CategoryOut])
def public_categories(db: Session = Depends(get_db)):
    return db.query(Category).filter(Category.is_active.is_(True)).order_by(Category.sort_order).all()


@public_router.get("/subcategories", response_model=list[SubcategoryOut])
def public_subcategories(category_id: int | None = None, db: Session = Depends(get_db)):
    q = db.query(Subcategory).filter(Subcategory.is_active.is_(True))
    if category_id:
        q = q.filter(Subcategory.category_id == category_id)
    return q.order_by(Subcategory.sort_order).all()


@public_router.get("/priorities", response_model=list[PriorityOut])
def public_priorities(db: Session = Depends(get_db)):
    return db.query(Priority).filter(Priority.is_active.is_(True)).order_by(Priority.level.desc()).all()


@public_router.get("/departments", response_model=list[DepartmentOut])
def public_departments(db: Session = Depends(get_db)):
    return db.query(Department).filter(Department.is_active.is_(True)).order_by(Department.name).all()


@public_router.get("/locations", response_model=list[LocationOut])
def public_locations(db: Session = Depends(get_db)):
    return db.query(Location).filter(Location.is_active.is_(True)).order_by(Location.name).all()


@public_router.post("/tickets", response_model=PublicTicketCreatedOut, status_code=201)
def create_public_ticket(payload: PublicTicketCreate, db: Session = Depends(get_db)):
    ticket, pin = public_svc.create_public_ticket(db, payload)
    return PublicTicketCreatedOut(**serialize_ticket(ticket), access_pin=pin)


@public_router.post("/tickets/lookup", response_model=TicketDetailOut)
def lookup_ticket(payload: PublicTicketLookup, db: Session = Depends(get_db)):
    ticket = public_svc.verify_ticket_access(db, payload.ticket_number, payload.access_pin)
    return public_svc.public_ticket_detail(ticket)


@public_router.post("/tickets/comments", response_model=TicketCommentOut, status_code=201)
def public_comment(payload: PublicTicketComment, db: Session = Depends(get_db)):
    c = public_svc.public_add_comment(db, payload.ticket_number, payload.access_pin, payload.body)
    return TicketCommentOut(
        id=c.id,
        ticket_id=c.ticket_id,
        author_id=c.author_id,
        author_name=c.author_name,
        body=c.body,
        is_internal=c.is_internal,
        created_at=c.created_at,
    )


@public_router.post("/tickets/close", response_model=TicketOut)
def public_close(payload: PublicTicketAction, db: Session = Depends(get_db)):
    ticket = public_svc.public_close(db, payload.ticket_number, payload.access_pin)
    return serialize_ticket(ticket)


@public_router.post("/tickets/reopen", response_model=TicketOut)
def public_reopen(payload: PublicTicketAction, db: Session = Depends(get_db)):
    if not payload.reason or len(payload.reason.strip()) < 3:
        from fastapi import HTTPException

        raise HTTPException(status_code=400, detail="Please explain why the issue is not fixed")
    ticket = public_svc.public_reopen(db, payload.ticket_number, payload.access_pin, payload.reason.strip())
    return serialize_ticket(ticket)
