import secrets

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.modules.support.models.ticket import Ticket, TicketStatusHistory
from app.modules.support.schemas.ticket import (
    PublicTicketCreate,
    TicketCommentCreate,
    TicketReopen,
)
from app.modules.support.services.ticket_service import (
    _compute_sla_due,
    _load_ticket,
    _status_by_code,
    add_comment,
    close_ticket,
    generate_ticket_number,
    reopen_ticket,
    serialize_ticket,
)
from app.shared.services.audit import notify_users_by_role, write_audit


def generate_access_pin(length: int = 6) -> str:
    # Numeric PIN, easier for staff to write down / share verbally
    return "".join(secrets.choice("0123456789") for _ in range(length))


def create_public_ticket(db: Session, data: PublicTicketCreate) -> tuple[Ticket, str]:
    pin = generate_access_pin()
    new_status = _status_by_code(db, "new")
    ticket = Ticket(
        ticket_number=generate_ticket_number(db),
        title=data.title,
        description=data.description,
        category_id=data.category_id,
        subcategory_id=data.subcategory_id,
        department_id=data.department_id,
        location_id=data.location_id,
        priority_id=data.priority_id,
        status_id=new_status.id,
        requester_id=None,
        requester_name=data.requester_name.strip(),
        access_pin_hash=hash_password(pin),
        contact_phone=data.contact_phone,
        contact_email=data.contact_email,
        sla_due_at=_compute_sla_due(db, data.priority_id),
    )
    db.add(ticket)
    db.flush()
    db.add(
        TicketStatusHistory(
            ticket_id=ticket.id,
            from_status_id=None,
            to_status_id=new_status.id,
            changed_by_id=None,
            note=f"Public ticket created by {ticket.requester_name}",
        )
    )
    write_audit(
        db,
        user_id=None,
        action="ticket.created",
        entity_type="ticket",
        entity_id=str(ticket.id),
        ticket_id=ticket.id,
        details=f"Public {ticket.ticket_number} by {ticket.requester_name}",
    )
    notify_users_by_role(
        db,
        role_code="technician",
        title="New ticket",
        message=f"{ticket.ticket_number}: {ticket.title}",
        event_type="ticket.new",
        ticket_id=ticket.id,
    )
    notify_users_by_role(
        db,
        role_code="support_lead",
        title="New ticket",
        message=f"{ticket.ticket_number}: {ticket.title}",
        event_type="ticket.new",
        ticket_id=ticket.id,
    )
    db.commit()
    return _load_ticket(db, ticket.id), pin


def verify_ticket_access(db: Session, ticket_number: str, access_pin: str) -> Ticket:
    ticket = (
        db.query(Ticket)
        .filter(Ticket.ticket_number == ticket_number.strip().upper())
        .first()
    )
    # Also try exact match in case of mixed case storage
    if not ticket:
        ticket = db.query(Ticket).filter(Ticket.ticket_number == ticket_number.strip()).first()
    if not ticket or not ticket.access_pin_hash:
        raise HTTPException(status_code=404, detail="Ticket not found or not publicly trackable")
    if not verify_password(access_pin.strip(), ticket.access_pin_hash):
        raise HTTPException(status_code=403, detail="Invalid ticket number or PIN")
    return _load_ticket(db, ticket.id)


def public_ticket_detail(ticket: Ticket) -> dict:
    data = serialize_ticket(ticket)
    comments = []
    for c in ticket.comments:
        if c.is_internal:
            continue
        comments.append(
            {
                "id": c.id,
                "ticket_id": c.ticket_id,
                "author_id": c.author_id,
                "author_name": c.author_name or (c.author.full_name if c.author else "Support"),
                "body": c.body,
                "is_internal": False,
                "created_at": c.created_at,
            }
        )
    history = []
    for h in ticket.status_history:
        history.append(
            {
                "id": h.id,
                "from_status_code": h.from_status.code if h.from_status else None,
                "to_status_code": h.to_status.code if h.to_status else None,
                "changed_by_id": h.changed_by_id,
                "note": h.note,
                "created_at": h.created_at,
            }
        )
    return {
        **data,
        "comments": comments,
        "attachments": [
            {
                "id": a.id,
                "ticket_id": a.ticket_id,
                "filename": a.filename,
                "content_type": a.content_type,
                "size_bytes": a.size_bytes,
                "uploaded_by_id": a.uploaded_by_id,
                "created_at": a.created_at,
            }
            for a in ticket.attachments
        ],
        "status_history": history,
        "assignments": [],
    }


def public_add_comment(db: Session, ticket_number: str, access_pin: str, body: str):
    ticket = verify_ticket_access(db, ticket_number, access_pin)
    return add_comment(
        db,
        None,
        ticket.id,
        TicketCommentCreate(body=body, is_internal=False),
        public=True,
    )


def public_close(db: Session, ticket_number: str, access_pin: str) -> Ticket:
    ticket = verify_ticket_access(db, ticket_number, access_pin)
    return close_ticket(db, None, ticket.id, public=True)


def public_reopen(db: Session, ticket_number: str, access_pin: str, reason: str) -> Ticket:
    ticket = verify_ticket_access(db, ticket_number, access_pin)
    return reopen_ticket(db, None, ticket.id, TicketReopen(reason=reason), public=True)
