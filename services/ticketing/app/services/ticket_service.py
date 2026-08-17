from __future__ import annotations

import secrets
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.core.deps import AuthContext
from app.core.security import hash_password, verify_password
from app.models.ticket import (
    Category,
    Department,
    Priority,
    Ticket,
    TicketComment,
    TicketNumberSequence,
    TicketStatus,
    TicketStatusHistory,
)

OPEN_CODES = {"new", "assigned", "in_progress", "pending", "reopened"}


def generate_access_pin(length: int = 6) -> str:
    return "".join(secrets.choice("0123456789") for _ in range(length))


def generate_ticket_number(db: Session) -> str:
    year = datetime.utcnow().year
    seq = db.query(TicketNumberSequence).filter(TicketNumberSequence.year == year).first()
    if not seq:
        seq = TicketNumberSequence(year=year, last_value=0)
        db.add(seq)
        db.flush()
    seq.last_value += 1
    db.flush()
    return f"MC-{year}-{seq.last_value:05d}"


def status_by_code(db: Session, code: str) -> TicketStatus:
    st = db.query(TicketStatus).filter(TicketStatus.code == code).first()
    if not st:
        raise HTTPException(status_code=500, detail=f"Missing status {code}")
    return st


def serialize_ticket(t: Ticket) -> dict:
    return {
        "id": t.id,
        "ticket_number": t.ticket_number,
        "title": t.title,
        "description": t.description,
        "status": t.status.code if t.status else None,
        "priority": t.priority.code if t.priority else None,
        "category": t.category.name if t.category else None,
        "department": t.department.name if t.department else None,
        "requester_name": t.requester_name,
        "requester_user_id": t.requester_user_id,
        "assigned_to_user_id": t.assigned_to_user_id,
        "assigned_to": f"user:{t.assigned_to_user_id}" if t.assigned_to_user_id else None,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }


def ticket_query(db: Session):
    return db.query(Ticket).options(
        joinedload(Ticket.status),
        joinedload(Ticket.priority),
        joinedload(Ticket.category),
        joinedload(Ticket.department),
    )


def create_ticket(
    db: Session,
    *,
    title: str,
    description: str,
    requester_name: str,
    department_id: int | None = None,
    category_id: int | None = None,
    priority_id: int | None = None,
    requester_user_id: int | None = None,
    contact_phone: str | None = None,
    contact_email: str | None = None,
    with_pin: bool = False,
) -> tuple[Ticket, str | None]:
    dept = (
        db.query(Department).filter(Department.id == department_id).first()
        if department_id
        else db.query(Department).order_by(Department.id.asc()).first()
    )
    cat = (
        db.query(Category).filter(Category.id == category_id).first()
        if category_id
        else db.query(Category).order_by(Category.id.asc()).first()
    )
    pri = (
        db.query(Priority).filter(Priority.id == priority_id).first()
        if priority_id
        else db.query(Priority).filter(Priority.code == "medium").first()
        or db.query(Priority).order_by(Priority.id.asc()).first()
    )
    if not dept or not cat or not pri:
        raise HTTPException(status_code=400, detail="Ticketing is not fully configured")

    new_status = status_by_code(db, "new")
    pin = generate_access_pin() if with_pin else None
    ticket = Ticket(
        ticket_number=generate_ticket_number(db),
        title=title[:255],
        description=description,
        category_id=cat.id,
        department_id=dept.id,
        priority_id=pri.id,
        status_id=new_status.id,
        requester_user_id=requester_user_id,
        requester_name=requester_name.strip(),
        access_pin_hash=hash_password(pin) if pin else None,
        contact_phone=contact_phone,
        contact_email=contact_email,
    )
    db.add(ticket)
    db.flush()
    db.add(
        TicketStatusHistory(
            ticket_id=ticket.id,
            from_status_id=None,
            to_status_id=new_status.id,
            changed_by_user_id=requester_user_id,
            note="Ticket created",
        )
    )
    db.commit()
    return ticket_query(db).filter(Ticket.id == ticket.id).first(), pin


def get_my_tickets(
    db: Session,
    auth: AuthContext,
    limit: int = 20,
    status: str | None = None,
) -> list[dict]:
    if not auth.has("ticketing.tickets.view_own", "ticketing.tickets.view_all"):
        raise HTTPException(status_code=403, detail="Permission denied by Ticketing System")
    q = ticket_query(db)
    if not auth.has("ticketing.tickets.view_all"):
        q = q.filter(
            or_(
                Ticket.requester_user_id == auth.user_id,
                Ticket.assigned_to_user_id == auth.user_id,
            )
        )
    if status:
        if status == "open":
            open_ids = [s.id for s in db.query(TicketStatus).filter(TicketStatus.code.in_(list(OPEN_CODES))).all()]
            q = q.filter(Ticket.status_id.in_(open_ids))
        else:
            st = db.query(TicketStatus).filter(TicketStatus.code == status).first()
            if st:
                q = q.filter(Ticket.status_id == st.id)
    rows = q.order_by(Ticket.created_at.desc()).limit(limit).all()
    return [serialize_ticket(t) for t in rows]


def search_tickets(
    db: Session,
    auth: AuthContext,
    query: str = "",
    limit: int = 15,
    status: str | None = None,
) -> list[dict]:
    if not auth.has("ticketing.tickets.view_own", "ticketing.tickets.view_all"):
        raise HTTPException(status_code=403, detail="Permission denied by Ticketing System")
    q = ticket_query(db)
    if not auth.has("ticketing.tickets.view_all"):
        q = q.filter(
            or_(
                Ticket.requester_user_id == auth.user_id,
                Ticket.assigned_to_user_id == auth.user_id,
            )
        )
    if status:
        if status == "open":
            open_ids = [s.id for s in db.query(TicketStatus).filter(TicketStatus.code.in_(list(OPEN_CODES))).all()]
            q = q.filter(Ticket.status_id.in_(open_ids))
        else:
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
    return [serialize_ticket(t) for t in rows]


def get_ticket(db: Session, auth: AuthContext, ticket_id: int | None = None, ticket_number: str | None = None) -> dict:
    if not auth.has("ticketing.tickets.view_own", "ticketing.tickets.view_all"):
        raise HTTPException(status_code=403, detail="Permission denied by Ticketing System")
    q = ticket_query(db)
    if ticket_id:
        q = q.filter(Ticket.id == ticket_id)
    elif ticket_number:
        q = q.filter(Ticket.ticket_number == ticket_number)
    else:
        raise HTTPException(status_code=400, detail="ticket_id or ticket_number required")
    t = q.first()
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    if not auth.has("ticketing.tickets.view_all") and t.requester_user_id != auth.user_id and t.assigned_to_user_id != auth.user_id:
        raise HTTPException(status_code=403, detail="Permission denied by Ticketing System")
    return serialize_ticket(t)


def get_ticket_statistics(db: Session, auth: AuthContext, scope: str = "own") -> dict:
    if scope == "hospital":
        if not auth.has("ticketing.tickets.view_all"):
            raise HTTPException(status_code=403, detail="Permission denied by Ticketing System")
        base = db.query(Ticket)
    else:
        if not auth.has("ticketing.tickets.stats", "ticketing.tickets.view_own"):
            raise HTTPException(status_code=403, detail="Permission denied by Ticketing System")
        base = db.query(Ticket).filter(
            or_(Ticket.requester_user_id == auth.user_id, Ticket.assigned_to_user_id == auth.user_id)
        )

    statuses = {s.code: s for s in db.query(TicketStatus).all()}
    by_status = {}
    for code, st in statuses.items():
        by_status[code] = base.filter(Ticket.status_id == st.id).with_entities(func.count(Ticket.id)).scalar() or 0
    open_ids = [statuses[c].id for c in OPEN_CODES if c in statuses]
    open_total = (
        base.filter(Ticket.status_id.in_(open_ids)).with_entities(func.count(Ticket.id)).scalar() or 0 if open_ids else 0
    )
    return {
        "scope": scope,
        "open_total": open_total,
        "pending": by_status.get("pending", 0),
        "resolved": by_status.get("resolved", 0),
        "closed": by_status.get("closed", 0),
        "by_status": by_status,
    }


def add_comment(db: Session, auth: AuthContext, ticket_id: int, body: str, is_internal: bool = False) -> dict:
    if not auth.has("ticketing.tickets.update", "ticketing.tickets.create"):
        raise HTTPException(status_code=403, detail="Permission denied by Ticketing System")
    t = ticket_query(db).filter(Ticket.id == ticket_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    c = TicketComment(
        ticket_id=t.id,
        author_user_id=auth.user_id,
        author_name=auth.full_name,
        body=body.strip(),
        is_internal=is_internal,
    )
    db.add(c)
    db.commit()
    return {"ok": True, "ticket_id": t.id, "comment_id": c.id}


def _load_mutable_ticket(db: Session, auth: AuthContext, ticket_id: int | None, ticket_number: str | None) -> Ticket:
    if not auth.has("ticketing.tickets.update"):
        raise HTTPException(status_code=403, detail="Permission denied by Ticketing System")
    q = ticket_query(db)
    if ticket_id:
        q = q.filter(Ticket.id == ticket_id)
    elif ticket_number:
        q = q.filter(Ticket.ticket_number == ticket_number.strip())
    else:
        raise HTTPException(status_code=400, detail="ticket_id or ticket_number required")
    t = q.first()
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return t


def assign_ticket(
    db: Session,
    auth: AuthContext,
    *,
    ticket_id: int | None = None,
    ticket_number: str | None = None,
    assignee_user_id: int | None = None,
) -> dict:
    t = _load_mutable_ticket(db, auth, ticket_id, ticket_number)
    target = assignee_user_id or auth.user_id
    t.assigned_to_user_id = target
    assigned = status_by_code(db, "assigned")
    if t.status and t.status.code in {"new", "reopened"}:
        prev = t.status_id
        t.status_id = assigned.id
        db.add(
            TicketStatusHistory(
                ticket_id=t.id,
                from_status_id=prev,
                to_status_id=assigned.id,
                changed_by_user_id=auth.user_id,
                note=f"Assigned to user {target}",
            )
        )
    db.commit()
    return serialize_ticket(ticket_query(db).filter(Ticket.id == t.id).first())


def update_ticket_status(
    db: Session,
    auth: AuthContext,
    *,
    status_code: str,
    ticket_id: int | None = None,
    ticket_number: str | None = None,
    note: str | None = None,
) -> dict:
    t = _load_mutable_ticket(db, auth, ticket_id, ticket_number)
    new_status = status_by_code(db, status_code)
    prev = t.status_id
    t.status_id = new_status.id
    db.add(
        TicketStatusHistory(
            ticket_id=t.id,
            from_status_id=prev,
            to_status_id=new_status.id,
            changed_by_user_id=auth.user_id,
            note=note or f"Status changed to {status_code}",
        )
    )
    db.commit()
    return serialize_ticket(ticket_query(db).filter(Ticket.id == t.id).first())


def verify_public_access(db: Session, ticket_number: str, access_pin: str) -> Ticket:
    t = ticket_query(db).filter(Ticket.ticket_number == ticket_number.strip()).first()
    if not t or not t.access_pin_hash or not verify_password(access_pin.strip(), t.access_pin_hash):
        raise HTTPException(status_code=404, detail="Ticket not found or invalid PIN")
    return t
