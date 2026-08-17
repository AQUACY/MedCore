from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import CurrentUser, get_user_permissions, require_permission
from app.modules.support.models.ticket import (
    Category,
    EscalationRule,
    Priority,
    SlaRule,
    Subcategory,
    Ticket,
    TicketAttachment,
    TicketStatus,
)
from app.modules.support.schemas.ticket import (
    CategoryCreate,
    CategoryOut,
    CategoryUpdate,
    EscalationRuleCreate,
    EscalationRuleOut,
    PriorityCreate,
    PriorityOut,
    SlaRuleCreate,
    SlaRuleOut,
    SubcategoryCreate,
    SubcategoryOut,
    TicketAssign,
    TicketAttachmentOut,
    TicketCommentCreate,
    TicketCommentOut,
    TicketCreate,
    TicketDetailOut,
    TicketOut,
    TicketReopen,
    TicketResolve,
    TicketSearchParams,
    TicketStatusChange,
    TicketStatusOut,
)
from app.modules.support.services import attachment_service
from app.modules.support.services.ticket_service import (
    accept_ticket,
    add_comment,
    assign_ticket,
    can_view_ticket,
    change_status,
    close_ticket,
    create_ticket,
    list_tickets,
    reopen_ticket,
    resolve_ticket,
    serialize_ticket,
    _load_ticket,
)
from app.shared.models import User
from app.shared.services.audit import write_audit

config_router = APIRouter(prefix="/config", tags=["config"])
tickets_router = APIRouter(prefix="/tickets", tags=["tickets"])


@config_router.get("/categories", response_model=list[CategoryOut])
def get_categories(db: Session = Depends(get_db), _: User = Depends(require_permission("ticket.create"))):
    return db.query(Category).filter(Category.is_active.is_(True)).order_by(Category.sort_order).all()


@config_router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(
    payload: CategoryCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("config.manage")),
):
    cat = Category(**payload.model_dump())
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


@config_router.patch("/categories/{cat_id}", response_model=CategoryOut)
def update_category(
    cat_id: int,
    payload: CategoryUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("config.manage")),
):
    cat = db.query(Category).filter(Category.id == cat_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(cat, k, v)
    db.commit()
    db.refresh(cat)
    return cat


@config_router.get("/subcategories", response_model=list[SubcategoryOut])
def get_subcategories(
    category_id: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("ticket.create")),
):
    q = db.query(Subcategory).filter(Subcategory.is_active.is_(True))
    if category_id:
        q = q.filter(Subcategory.category_id == category_id)
    return q.order_by(Subcategory.sort_order).all()


@config_router.post("/subcategories", response_model=SubcategoryOut, status_code=201)
def create_subcategory(
    payload: SubcategoryCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("config.manage")),
):
    sub = Subcategory(**payload.model_dump())
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return sub


@config_router.get("/priorities", response_model=list[PriorityOut])
def get_priorities(db: Session = Depends(get_db), _: User = Depends(require_permission("ticket.create"))):
    return db.query(Priority).filter(Priority.is_active.is_(True)).order_by(Priority.level.desc()).all()


@config_router.post("/priorities", response_model=PriorityOut, status_code=201)
def create_priority(
    payload: PriorityCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("config.manage")),
):
    pr = Priority(**payload.model_dump())
    db.add(pr)
    db.commit()
    db.refresh(pr)
    return pr


@config_router.get("/sla-rules", response_model=list[SlaRuleOut])
def get_sla_rules(db: Session = Depends(get_db), _: User = Depends(require_permission("config.manage", "report.view"))):
    return db.query(SlaRule).all()


@config_router.post("/sla-rules", response_model=SlaRuleOut, status_code=201)
def create_sla_rule(
    payload: SlaRuleCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("config.manage")),
):
    rule = SlaRule(**payload.model_dump())
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


@config_router.get("/escalation-rules", response_model=list[EscalationRuleOut])
def get_escalation_rules(db: Session = Depends(get_db), _: User = Depends(require_permission("config.manage"))):
    return db.query(EscalationRule).all()


@config_router.post("/escalation-rules", response_model=EscalationRuleOut, status_code=201)
def create_escalation_rule(
    payload: EscalationRuleCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("config.manage")),
):
    rule = EscalationRule(**payload.model_dump())
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


@config_router.get("/statuses", response_model=list[TicketStatusOut])
def get_statuses(db: Session = Depends(get_db), _: User = Depends(require_permission("ticket.create"))):
    return db.query(TicketStatus).filter(TicketStatus.is_active.is_(True)).order_by(TicketStatus.sort_order).all()


def _detail(ticket: Ticket, include_internal: bool) -> TicketDetailOut:
    base = serialize_ticket(ticket)
    comments = []
    for c in ticket.comments:
        if c.is_internal and not include_internal:
            continue
        comments.append(
            TicketCommentOut(
                id=c.id,
                ticket_id=c.ticket_id,
                author_id=c.author_id,
                author_name=c.author_name or (c.author.full_name if c.author else None),
                body=c.body,
                is_internal=c.is_internal,
                created_at=c.created_at,
            )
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
    return TicketDetailOut(
        **base,
        comments=comments,
        attachments=ticket.attachments,
        status_history=history,
        assignments=ticket.assignments,
    )


@tickets_router.post("", response_model=TicketOut, status_code=201)
def create(
    payload: TicketCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ticket.create")),
):
    ticket = create_ticket(db, user, payload)
    return serialize_ticket(ticket)


@tickets_router.get("", response_model=list[TicketOut])
def search(
    user: CurrentUser,
    q: str | None = None,
    ticket_number: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    category_id: int | None = None,
    department_id: int | None = None,
    assigned_to_id: int | None = None,
    requester_id: int | None = None,
    overdue_only: bool = False,
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
):
    params = TicketSearchParams(
        q=q,
        ticket_number=ticket_number,
        status=status,
        priority=priority,
        category_id=category_id,
        department_id=department_id,
        assigned_to_id=assigned_to_id,
        requester_id=requester_id,
        overdue_only=overdue_only,
    )
    tickets = list_tickets(db, user, params, skip=skip, limit=limit)
    return [serialize_ticket(t) for t in tickets]


@tickets_router.get("/{ticket_id}", response_model=TicketDetailOut)
def get_ticket(ticket_id: int, user: CurrentUser, db: Session = Depends(get_db)):
    ticket = _load_ticket(db, ticket_id)
    if not can_view_ticket(user, ticket):
        raise HTTPException(status_code=403, detail="Not allowed")
    perms = get_user_permissions(user)
    return _detail(ticket, include_internal="ticket.internal_note" in perms)


@tickets_router.post("/{ticket_id}/status", response_model=TicketOut)
def update_status(
    ticket_id: int,
    payload: TicketStatusChange,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ticket.update_status")),
):
    return serialize_ticket(change_status(db, user, ticket_id, payload))


@tickets_router.post("/{ticket_id}/assign", response_model=TicketOut)
def assign(
    ticket_id: int,
    payload: TicketAssign,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ticket.assign")),
):
    return serialize_ticket(assign_ticket(db, user, ticket_id, payload))


@tickets_router.post("/{ticket_id}/accept", response_model=TicketOut)
def accept(
    ticket_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ticket.accept")),
):
    return serialize_ticket(accept_ticket(db, user, ticket_id))


@tickets_router.post("/{ticket_id}/resolve", response_model=TicketOut)
def resolve(
    ticket_id: int,
    payload: TicketResolve,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ticket.resolve")),
):
    return serialize_ticket(resolve_ticket(db, user, ticket_id, payload))


@tickets_router.post("/{ticket_id}/close", response_model=TicketOut)
def close(
    ticket_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ticket.close")),
):
    return serialize_ticket(close_ticket(db, user, ticket_id))


@tickets_router.post("/{ticket_id}/reopen", response_model=TicketOut)
def reopen(
    ticket_id: int,
    payload: TicketReopen,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ticket.reopen")),
):
    return serialize_ticket(reopen_ticket(db, user, ticket_id, payload))


@tickets_router.post("/{ticket_id}/comments", response_model=TicketCommentOut, status_code=201)
def comment(
    ticket_id: int,
    payload: TicketCommentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ticket.comment", "ticket.internal_note")),
):
    c = add_comment(db, user, ticket_id, payload)
    return TicketCommentOut(
        id=c.id,
        ticket_id=c.ticket_id,
        author_id=c.author_id,
        author_name=user.full_name,
        body=c.body,
        is_internal=c.is_internal,
        created_at=c.created_at,
    )


@tickets_router.post("/{ticket_id}/attachments", response_model=TicketAttachmentOut, status_code=201)
async def upload_attachment(
    ticket_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ticket.attach")),
):
    ticket = _load_ticket(db, ticket_id)
    if not can_view_ticket(user, ticket):
        raise HTTPException(status_code=403, detail="Not allowed")
    att = await attachment_service.save_attachment(db, user, ticket, file)
    write_audit(
        db,
        user_id=user.id,
        action="ticket.attachment_uploaded",
        entity_type="ticket",
        entity_id=str(ticket.id),
        ticket_id=ticket.id,
        details=att.filename,
    )
    db.commit()
    db.refresh(att)
    return att


@tickets_router.get("/{ticket_id}/attachments/{attachment_id}/download")
def download_attachment(
    ticket_id: int,
    attachment_id: int,
    user: CurrentUser,
    db: Session = Depends(get_db),
):
    ticket = _load_ticket(db, ticket_id)
    if not can_view_ticket(user, ticket):
        raise HTTPException(status_code=403, detail="Not allowed")
    att = (
        db.query(TicketAttachment)
        .filter(TicketAttachment.id == attachment_id, TicketAttachment.ticket_id == ticket_id)
        .first()
    )
    if not att:
        raise HTTPException(status_code=404, detail="Attachment not found")
    return FileResponse(att.storage_path, filename=att.filename, media_type=att.content_type)
