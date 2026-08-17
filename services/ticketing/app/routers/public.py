from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services import ticket_service as svc

router = APIRouter(prefix="/api/v1/public", tags=["public"])


class PublicCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=5)
    requester_name: str = Field(min_length=2, max_length=200)
    department_id: int | None = None
    category_id: int | None = None
    priority_id: int | None = None
    contact_phone: str | None = None
    contact_email: str | None = None


class PublicLookup(BaseModel):
    ticket_number: str
    access_pin: str


@router.get("/meta")
def public_meta(db: Session = Depends(get_db)):
    from app.models.ticket import Category, Department, Priority

    return {
        "departments": [{"id": d.id, "name": d.name, "code": d.code} for d in db.query(Department).all()],
        "categories": [{"id": c.id, "name": c.name, "code": c.code} for c in db.query(Category).all()],
        "priorities": [{"id": p.id, "name": p.name, "code": p.code} for p in db.query(Priority).all()],
    }


@router.post("/tickets")
def create_public_ticket(payload: PublicCreate, db: Session = Depends(get_db)):
    ticket, pin = svc.create_ticket(
        db,
        title=payload.title,
        description=payload.description,
        requester_name=payload.requester_name,
        department_id=payload.department_id,
        category_id=payload.category_id,
        priority_id=payload.priority_id,
        contact_phone=payload.contact_phone,
        contact_email=payload.contact_email,
        with_pin=True,
    )
    data = svc.serialize_ticket(ticket)
    data["access_pin"] = pin
    return data


@router.post("/tickets/lookup")
def lookup_ticket(payload: PublicLookup, db: Session = Depends(get_db)):
    ticket = svc.verify_public_access(db, payload.ticket_number, payload.access_pin)
    return svc.serialize_ticket(ticket)
