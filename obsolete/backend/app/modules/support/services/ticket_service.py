from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.deps import get_user_permissions
from app.modules.support.models.ticket import (
    Priority,
    SlaRule,
    Ticket,
    TicketAssignment,
    TicketComment,
    TicketNumberSequence,
    TicketStatus,
    TicketStatusHistory,
)
from app.modules.support.schemas.ticket import (
    TicketAssign,
    TicketCommentCreate,
    TicketCreate,
    TicketReopen,
    TicketResolve,
    TicketSearchParams,
    TicketStatusChange,
)
from app.shared.models import User
from app.shared.services.audit import notify_user, notify_users_by_role, write_audit

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "new": {"acknowledged", "assigned", "in_progress"},
    "acknowledged": {"assigned", "in_progress"},
    "assigned": {"in_progress", "pending", "acknowledged"},
    "in_progress": {"pending", "resolved", "assigned"},
    "pending": {"in_progress", "resolved"},
    "resolved": {"closed", "reopened"},
    "closed": {"reopened"},
    "reopened": {"assigned", "in_progress"},
}


def _status_by_code(db: Session, code: str) -> TicketStatus:
    st = db.query(TicketStatus).filter(TicketStatus.code == code).first()
    if not st:
        raise HTTPException(status_code=400, detail=f"Unknown status: {code}")
    return st


def generate_ticket_number(db: Session) -> str:
    settings = get_settings()
    pattern = settings.ticket_number_pattern
    year = datetime.now(UTC).year
    seq = (
        db.query(TicketNumberSequence)
        .filter(TicketNumberSequence.pattern == pattern, TicketNumberSequence.year == year)
        .with_for_update()
        .first()
    )
    if not seq:
        seq = TicketNumberSequence(pattern=pattern, year=year, last_number=0)
        db.add(seq)
        db.flush()
    seq.last_number += 1
    number = str(seq.last_number).zfill(5)
    return pattern.replace("{YYYY}", str(year)).replace("{#####}", number)


def _compute_sla_due(db: Session, priority_id: int) -> datetime | None:
    rule = db.query(SlaRule).filter(SlaRule.priority_id == priority_id, SlaRule.is_active.is_(True)).first()
    if not rule:
        return None
    return datetime.now(UTC) + timedelta(minutes=rule.resolve_minutes)


def serialize_ticket(ticket: Ticket) -> dict:
    return {
        "id": ticket.id,
        "ticket_number": ticket.ticket_number,
        "title": ticket.title,
        "description": ticket.description,
        "category_id": ticket.category_id,
        "subcategory_id": ticket.subcategory_id,
        "department_id": ticket.department_id,
        "location_id": ticket.location_id,
        "priority_id": ticket.priority_id,
        "status_id": ticket.status_id,
        "status_code": ticket.status.code if ticket.status else None,
        "status_name": ticket.status.name if ticket.status else None,
        "priority_code": ticket.priority.code if ticket.priority else None,
        "priority_name": ticket.priority.name if ticket.priority else None,
        "category_name": ticket.category.name if ticket.category else None,
        "requester_id": ticket.requester_id,
        "requester_name": ticket.requester_name
        or (ticket.requester.full_name if ticket.requester else None),
        "assigned_to_id": ticket.assigned_to_id,
        "assigned_to_name": ticket.assigned_to.full_name if ticket.assigned_to else None,
        "assigned_team_id": ticket.assigned_team_id,
        "contact_phone": ticket.contact_phone,
        "contact_email": ticket.contact_email,
        "resolution_note": ticket.resolution_note,
        "acknowledged_at": ticket.acknowledged_at,
        "assigned_at": ticket.assigned_at,
        "accepted_at": ticket.accepted_at,
        "resolved_at": ticket.resolved_at,
        "closed_at": ticket.closed_at,
        "sla_due_at": ticket.sla_due_at,
        "is_overdue": ticket.is_overdue,
        "escalated": ticket.escalated,
        "created_at": ticket.created_at,
        "updated_at": ticket.updated_at,
    }


def _load_ticket(db: Session, ticket_id: int) -> Ticket:
    ticket = (
        db.query(Ticket)
        .options(
            joinedload(Ticket.status),
            joinedload(Ticket.priority),
            joinedload(Ticket.category),
            joinedload(Ticket.department),
            joinedload(Ticket.location),
            joinedload(Ticket.requester),
            joinedload(Ticket.assigned_to),
            joinedload(Ticket.comments).joinedload(TicketComment.author),
            joinedload(Ticket.attachments),
            joinedload(Ticket.status_history).joinedload(TicketStatusHistory.from_status),
            joinedload(Ticket.status_history).joinedload(TicketStatusHistory.to_status),
            joinedload(Ticket.assignments),
        )
        .filter(Ticket.id == ticket_id)
        .first()
    )
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return ticket


def can_view_ticket(user: User, ticket: Ticket) -> bool:
    perms = get_user_permissions(user)
    if "ticket.view_all" in perms:
        return True
    if "ticket.view_own" in perms and ticket.requester_id == user.id:
        return True
    if "ticket.view_assigned" in perms and ticket.assigned_to_id == user.id:
        return True
    if "ticket.view_team" in perms:
        return True
    return False


def create_ticket(db: Session, user: User, data: TicketCreate) -> Ticket:
    new_status = _status_by_code(db, "new")
    ticket = Ticket(
        ticket_number=generate_ticket_number(db),
        title=data.title,
        description=data.description,
        category_id=data.category_id,
        subcategory_id=data.subcategory_id,
        department_id=data.department_id or user.department_id,
        location_id=data.location_id,
        priority_id=data.priority_id,
        status_id=new_status.id,
        requester_id=user.id,
        requester_name=data.requester_name or user.full_name,
        contact_phone=data.contact_phone or user.phone,
        contact_email=data.contact_email or user.email,
        sla_due_at=_compute_sla_due(db, data.priority_id),
    )
    db.add(ticket)
    db.flush()
    db.add(
        TicketStatusHistory(
            ticket_id=ticket.id,
            from_status_id=None,
            to_status_id=new_status.id,
            changed_by_id=user.id,
            note="Ticket created",
        )
    )
    write_audit(
        db,
        user_id=user.id,
        action="ticket.created",
        entity_type="ticket",
        entity_id=str(ticket.id),
        ticket_id=ticket.id,
        details=f"Created {ticket.ticket_number}",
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
    return _load_ticket(db, ticket.id)


def list_tickets(db: Session, user: User, params: TicketSearchParams, skip: int = 0, limit: int = 50) -> list[Ticket]:
    perms = get_user_permissions(user)
    q = db.query(Ticket).options(
        joinedload(Ticket.status),
        joinedload(Ticket.priority),
        joinedload(Ticket.category),
        joinedload(Ticket.requester),
        joinedload(Ticket.assigned_to),
    )

    if "ticket.view_all" in perms or "ticket.view_team" in perms:
        pass
    elif "ticket.view_assigned" in perms:
        q = q.filter(
            or_(
                Ticket.assigned_to_id == user.id,
                Ticket.requester_id == user.id,
                Ticket.assigned_to_id.is_(None),
            )
        )
    else:
        q = q.filter(Ticket.requester_id == user.id)

    if params.q:
        like = f"%{params.q}%"
        q = q.filter(
            or_(
                Ticket.title.ilike(like),
                Ticket.description.ilike(like),
                Ticket.ticket_number.ilike(like),
            )
        )
    if params.ticket_number:
        q = q.filter(Ticket.ticket_number.ilike(f"%{params.ticket_number}%"))
    if params.status:
        st = db.query(TicketStatus).filter(TicketStatus.code == params.status).first()
        if st:
            q = q.filter(Ticket.status_id == st.id)
    if params.priority:
        pr = db.query(Priority).filter(Priority.code == params.priority).first()
        if pr:
            q = q.filter(Ticket.priority_id == pr.id)
    if params.category_id:
        q = q.filter(Ticket.category_id == params.category_id)
    if params.department_id:
        q = q.filter(Ticket.department_id == params.department_id)
    if params.assigned_to_id:
        q = q.filter(Ticket.assigned_to_id == params.assigned_to_id)
    if params.requester_id:
        q = q.filter(Ticket.requester_id == params.requester_id)
    if params.date_from:
        q = q.filter(Ticket.created_at >= params.date_from)
    if params.date_to:
        q = q.filter(Ticket.created_at <= params.date_to)
    if params.overdue_only:
        q = q.filter(Ticket.is_overdue.is_(True))

    return q.order_by(Ticket.created_at.desc()).offset(skip).limit(limit).all()


def change_status(db: Session, user: User, ticket_id: int, data: TicketStatusChange) -> Ticket:
    ticket = _load_ticket(db, ticket_id)
    if not can_view_ticket(user, ticket):
        raise HTTPException(status_code=403, detail="Not allowed")
    current = ticket.status.code
    target = data.status_code
    if target not in ALLOWED_TRANSITIONS.get(current, set()):
        raise HTTPException(
            status_code=400,
            detail=f"Transition {current} → {target} is not allowed",
        )
    new_status = _status_by_code(db, target)
    old_id = ticket.status_id
    ticket.status_id = new_status.id
    now = datetime.now(UTC)
    if target == "acknowledged" and not ticket.acknowledged_at:
        ticket.acknowledged_at = now
    if target == "in_progress" and not ticket.accepted_at:
        ticket.accepted_at = now
    db.add(
        TicketStatusHistory(
            ticket_id=ticket.id,
            from_status_id=old_id,
            to_status_id=new_status.id,
            changed_by_id=user.id,
            note=data.note,
        )
    )
    write_audit(
        db,
        user_id=user.id,
        action="ticket.status_changed",
        entity_type="ticket",
        entity_id=str(ticket.id),
        ticket_id=ticket.id,
        details=f"{current} → {target}",
    )
    if ticket.requester_id:
        notify_user(
            db,
            user_id=ticket.requester_id,
            title="Ticket status updated",
            message=f"{ticket.ticket_number} is now {new_status.name}",
            event_type="ticket.status",
            ticket_id=ticket.id,
        )
    db.commit()
    return _load_ticket(db, ticket.id)


def assign_ticket(db: Session, user: User, ticket_id: int, data: TicketAssign) -> Ticket:
    if not data.assigned_to_id and not data.assigned_team_id:
        raise HTTPException(status_code=400, detail="Provide assigned_to_id or assigned_team_id")
    ticket = _load_ticket(db, ticket_id)
    for a in ticket.assignments:
        if a.is_current:
            a.is_current = False
    assignment = TicketAssignment(
        ticket_id=ticket.id,
        assigned_by_id=user.id,
        assigned_to_id=data.assigned_to_id,
        assigned_team_id=data.assigned_team_id,
        reassignment_reason=data.reassignment_reason,
        is_current=True,
    )
    db.add(assignment)
    ticket.assigned_to_id = data.assigned_to_id
    ticket.assigned_team_id = data.assigned_team_id
    ticket.assigned_at = datetime.now(UTC)
    assigned_status = _status_by_code(db, "assigned")
    if ticket.status.code in {"new", "acknowledged", "reopened"}:
        old_id = ticket.status_id
        ticket.status_id = assigned_status.id
        db.add(
            TicketStatusHistory(
                ticket_id=ticket.id,
                from_status_id=old_id,
                to_status_id=assigned_status.id,
                changed_by_id=user.id,
                note=data.reassignment_reason or "Ticket assigned",
            )
        )
    action = "ticket.reassigned" if data.reassignment_reason else "ticket.assigned"
    write_audit(
        db,
        user_id=user.id,
        action=action,
        entity_type="ticket",
        entity_id=str(ticket.id),
        ticket_id=ticket.id,
        details=data.reassignment_reason,
    )
    if data.assigned_to_id:
        notify_user(
            db,
            user_id=data.assigned_to_id,
            title="Ticket assigned",
            message=f"You have been assigned {ticket.ticket_number}",
            event_type="ticket.assigned",
            ticket_id=ticket.id,
        )
    db.commit()
    return _load_ticket(db, ticket.id)


def accept_ticket(db: Session, user: User, ticket_id: int) -> Ticket:
    ticket = _load_ticket(db, ticket_id)
    if ticket.assigned_to_id and ticket.assigned_to_id != user.id:
        raise HTTPException(status_code=403, detail="Ticket is assigned to another technician")
    ticket.accepted_at = datetime.now(UTC)
    ticket.assigned_to_id = user.id
    for a in ticket.assignments:
        if a.is_current and a.assigned_to_id == user.id:
            a.accepted_at = ticket.accepted_at
    in_progress = _status_by_code(db, "in_progress")
    if ticket.status.code != "in_progress":
        old_id = ticket.status_id
        ticket.status_id = in_progress.id
        db.add(
            TicketStatusHistory(
                ticket_id=ticket.id,
                from_status_id=old_id,
                to_status_id=in_progress.id,
                changed_by_id=user.id,
                note="Ticket accepted",
            )
        )
    write_audit(
        db,
        user_id=user.id,
        action="ticket.accepted",
        entity_type="ticket",
        entity_id=str(ticket.id),
        ticket_id=ticket.id,
    )
    db.commit()
    return _load_ticket(db, ticket.id)


def resolve_ticket(db: Session, user: User, ticket_id: int, data: TicketResolve) -> Ticket:
    ticket = _load_ticket(db, ticket_id)
    if ticket.status.code not in {"in_progress", "pending", "assigned"}:
        raise HTTPException(status_code=400, detail="Ticket cannot be resolved from current status")
    resolved = _status_by_code(db, "resolved")
    old_id = ticket.status_id
    ticket.status_id = resolved.id
    ticket.resolution_note = data.resolution_note
    ticket.resolved_at = datetime.now(UTC)
    db.add(
        TicketStatusHistory(
            ticket_id=ticket.id,
            from_status_id=old_id,
            to_status_id=resolved.id,
            changed_by_id=user.id,
            note=data.resolution_note,
        )
    )
    write_audit(
        db,
        user_id=user.id,
        action="ticket.resolved",
        entity_type="ticket",
        entity_id=str(ticket.id),
        ticket_id=ticket.id,
        details=data.resolution_note,
    )
    if ticket.requester_id:
        notify_user(
            db,
            user_id=ticket.requester_id,
            title="Ticket resolved",
            message=f"{ticket.ticket_number} has been marked resolved. Please confirm.",
            event_type="ticket.resolved",
            ticket_id=ticket.id,
        )
    db.commit()
    return _load_ticket(db, ticket.id)


def close_ticket(db: Session, user: User | None, ticket_id: int, *, public: bool = False) -> Ticket:
    ticket = _load_ticket(db, ticket_id)
    if ticket.status.code != "resolved":
        raise HTTPException(status_code=400, detail="Only resolved tickets can be closed")
    if not public:
        assert user is not None
        perms = get_user_permissions(user)
        if ticket.requester_id != user.id and "ticket.view_all" not in perms:
            raise HTTPException(status_code=403, detail="Only requester or admin can close")
    closed = _status_by_code(db, "closed")
    old_id = ticket.status_id
    ticket.status_id = closed.id
    ticket.closed_at = datetime.now(UTC)
    db.add(
        TicketStatusHistory(
            ticket_id=ticket.id,
            from_status_id=old_id,
            to_status_id=closed.id,
            changed_by_id=None if public else user.id,
            note="Resolution confirmed by requester" if public else "Resolution confirmed",
        )
    )
    write_audit(
        db,
        user_id=None if public else (user.id if user else None),
        action="ticket.closed",
        entity_type="ticket",
        entity_id=str(ticket.id),
        ticket_id=ticket.id,
        details="public" if public else None,
    )
    db.commit()
    return _load_ticket(db, ticket.id)


def reopen_ticket(db: Session, user: User | None, ticket_id: int, data: TicketReopen, *, public: bool = False) -> Ticket:
    ticket = _load_ticket(db, ticket_id)
    if ticket.status.code not in {"resolved", "closed"}:
        raise HTTPException(status_code=400, detail="Only resolved/closed tickets can be reopened")
    reopened = _status_by_code(db, "reopened")
    old_id = ticket.status_id
    ticket.status_id = reopened.id
    ticket.resolved_at = None
    ticket.closed_at = None
    ticket.resolution_note = None
    db.add(
        TicketStatusHistory(
            ticket_id=ticket.id,
            from_status_id=old_id,
            to_status_id=reopened.id,
            changed_by_id=None if public else (user.id if user else None),
            note=data.reason,
        )
    )
    write_audit(
        db,
        user_id=None if public else (user.id if user else None),
        action="ticket.reopened",
        entity_type="ticket",
        entity_id=str(ticket.id),
        ticket_id=ticket.id,
        details=data.reason,
    )
    if ticket.assigned_to_id:
        notify_user(
            db,
            user_id=ticket.assigned_to_id,
            title="Ticket reopened",
            message=f"{ticket.ticket_number} was reopened: {data.reason}",
            event_type="ticket.reopened",
            ticket_id=ticket.id,
        )
    db.commit()
    return _load_ticket(db, ticket.id)


def add_comment(db: Session, user: User | None, ticket_id: int, data: TicketCommentCreate, *, public: bool = False) -> TicketComment:
    ticket = _load_ticket(db, ticket_id)
    if public:
        if data.is_internal:
            raise HTTPException(status_code=403, detail="Cannot add internal notes")
    else:
        assert user is not None
        if not can_view_ticket(user, ticket):
            raise HTTPException(status_code=403, detail="Not allowed")
        perms = get_user_permissions(user)
        if data.is_internal and "ticket.internal_note" not in perms:
            raise HTTPException(status_code=403, detail="Cannot add internal notes")
    comment = TicketComment(
        ticket_id=ticket.id,
        author_id=None if public else (user.id if user else None),
        author_name=(ticket.requester_name or "Requester") if public else (user.full_name if user else None),
        body=data.body,
        is_internal=data.is_internal,
    )
    db.add(comment)
    write_audit(
        db,
        user_id=None if public else (user.id if user else None),
        action="ticket.comment_added",
        entity_type="ticket",
        entity_id=str(ticket.id),
        ticket_id=ticket.id,
        details="internal" if data.is_internal else "public",
    )
    if not public and user:
        recipients = set()
        if ticket.requester_id:
            recipients.add(ticket.requester_id)
        if ticket.assigned_to_id:
            recipients.add(ticket.assigned_to_id)
        for uid in recipients:
            if uid == user.id:
                continue
            if data.is_internal and uid == ticket.requester_id:
                continue
            notify_user(
                db,
                user_id=uid,
                title="New comment",
                message=f"New comment on {ticket.ticket_number}",
                event_type="ticket.comment",
                ticket_id=ticket.id,
            )
    elif public and ticket.assigned_to_id:
        notify_user(
            db,
            user_id=ticket.assigned_to_id,
            title="Requester comment",
            message=f"New comment on {ticket.ticket_number}",
            event_type="ticket.comment",
            ticket_id=ticket.id,
        )
    db.commit()
    db.refresh(comment)
    return comment


def mark_overdue_tickets(db: Session) -> int:
    now = datetime.now(UTC)
    closed = db.query(TicketStatus).filter(TicketStatus.code.in_(["closed", "resolved"])).all()
    closed_ids = [s.id for s in closed]
    tickets = (
        db.query(Ticket)
        .filter(
            Ticket.sla_due_at.isnot(None),
            Ticket.sla_due_at < now,
            Ticket.is_overdue.is_(False),
            Ticket.status_id.notin_(closed_ids) if closed_ids else True,
        )
        .all()
    )
    for t in tickets:
        t.is_overdue = True
    db.commit()
    return len(tickets)
