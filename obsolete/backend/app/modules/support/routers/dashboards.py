from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_permission
from app.modules.support.models.ticket import Category, Priority, Ticket, TicketStatus
from app.shared.models import Department, User

dash_router = APIRouter(prefix="/dashboards", tags=["dashboards"])
reports_router = APIRouter(prefix="/reports", tags=["reports"])


def _status_map(db: Session) -> dict[str, int]:
    return {s.code: s.id for s in db.query(TicketStatus).all()}


def _count_by_status(db: Session, status_ids: list[int], **filters) -> int:
    q = db.query(func.count(Ticket.id)).filter(Ticket.status_id.in_(status_ids))
    for k, v in filters.items():
        q = q.filter(getattr(Ticket, k) == v)
    return q.scalar() or 0


@dash_router.get("/staff")
def staff_dashboard(db: Session = Depends(get_db), user: User = Depends(require_permission("dashboard.staff"))):
    sm = _status_map(db)
    open_codes = ["new", "acknowledged", "assigned", "in_progress", "pending", "reopened"]
    open_ids = [sm[c] for c in open_codes if c in sm]
    resolved_ids = [sm[c] for c in ["resolved", "closed"] if c in sm]
    my_open = (
        db.query(Ticket)
        .filter(Ticket.requester_id == user.id, Ticket.status_id.in_(open_ids))
        .order_by(Ticket.created_at.desc())
        .limit(10)
        .all()
    )
    my_resolved = (
        db.query(Ticket)
        .filter(Ticket.requester_id == user.id, Ticket.status_id.in_(resolved_ids))
        .order_by(Ticket.updated_at.desc())
        .limit(10)
        .all()
    )
    recent = (
        db.query(Ticket)
        .filter(Ticket.requester_id == user.id)
        .order_by(Ticket.created_at.desc())
        .limit(10)
        .all()
    )
    return {
        "open_count": _count_by_status(db, open_ids, requester_id=user.id),
        "resolved_count": _count_by_status(db, resolved_ids, requester_id=user.id),
        "my_open": [_brief(t) for t in my_open],
        "my_resolved": [_brief(t) for t in my_resolved],
        "recent": [_brief(t) for t in recent],
    }


@dash_router.get("/technician")
def technician_dashboard(
    db: Session = Depends(get_db), user: User = Depends(require_permission("dashboard.technician"))
):
    sm = _status_map(db)

    def tickets_for(*codes, assigned=True):
        ids = [sm[c] for c in codes if c in sm]
        q = db.query(Ticket).filter(Ticket.status_id.in_(ids))
        if assigned:
            q = q.filter(Ticket.assigned_to_id == user.id)
        return q.order_by(Ticket.created_at.desc()).limit(20).all()

    return {
        "assigned": [_brief(t) for t in tickets_for("assigned", "in_progress", "pending")],
        "new": [_brief(t) for t in tickets_for("new", assigned=False)],
        "in_progress": [_brief(t) for t in tickets_for("in_progress")],
        "pending": [_brief(t) for t in tickets_for("pending")],
        "overdue": [
            _brief(t)
            for t in db.query(Ticket)
            .filter(Ticket.assigned_to_id == user.id, Ticket.is_overdue.is_(True))
            .limit(20)
            .all()
        ],
        "critical": [
            _brief(t)
            for t in db.query(Ticket)
            .join(Priority)
            .filter(Priority.code == "critical", Ticket.assigned_to_id == user.id)
            .limit(20)
            .all()
        ],
    }


@dash_router.get("/management")
def management_dashboard(
    db: Session = Depends(get_db), _: User = Depends(require_permission("dashboard.management"))
):
    sm = _status_map(db)
    open_ids = [sm[c] for c in ["new", "acknowledged", "assigned", "in_progress", "pending", "reopened"] if c in sm]
    total = db.query(func.count(Ticket.id)).scalar() or 0
    open_count = db.query(func.count(Ticket.id)).filter(Ticket.status_id.in_(open_ids)).scalar() or 0
    unassigned = (
        db.query(func.count(Ticket.id))
        .filter(Ticket.assigned_to_id.is_(None), Ticket.status_id.in_(open_ids))
        .scalar()
        or 0
    )
    critical_prio = db.query(Priority).filter(Priority.code == "critical").first()
    critical = 0
    if critical_prio:
        critical = (
            db.query(func.count(Ticket.id))
            .filter(Ticket.priority_id == critical_prio.id, Ticket.status_id.in_(open_ids))
            .scalar()
            or 0
        )
    overdue = db.query(func.count(Ticket.id)).filter(Ticket.is_overdue.is_(True), Ticket.status_id.in_(open_ids)).scalar() or 0

    by_dept = (
        db.query(Department.name, func.count(Ticket.id))
        .outerjoin(Ticket, Ticket.department_id == Department.id)
        .group_by(Department.name)
        .all()
    )
    by_cat = (
        db.query(Category.name, func.count(Ticket.id))
        .outerjoin(Ticket, Ticket.category_id == Category.id)
        .group_by(Category.name)
        .all()
    )

    tech_role_users = (
        db.query(User)
        .filter(User.is_active.is_(True))
        .all()
    )
    workload = []
    in_progress_id = sm.get("in_progress")
    for u in tech_role_users:
        roles = {r.code for r in u.roles}
        if not roles.intersection({"technician", "support_lead", "admin"}):
            continue
        open_n = (
            db.query(func.count(Ticket.id))
            .filter(Ticket.assigned_to_id == u.id, Ticket.status_id.in_(open_ids))
            .scalar()
            or 0
        )
        ip_n = 0
        if in_progress_id:
            ip_n = (
                db.query(func.count(Ticket.id))
                .filter(Ticket.assigned_to_id == u.id, Ticket.status_id == in_progress_id)
                .scalar()
                or 0
            )
        od_n = (
            db.query(func.count(Ticket.id))
            .filter(Ticket.assigned_to_id == u.id, Ticket.is_overdue.is_(True))
            .scalar()
            or 0
        )
        workload.append({"staff": u.full_name, "user_id": u.id, "open": open_n, "in_progress": ip_n, "overdue": od_n})

    resolved_ids = [sm[c] for c in ["resolved", "closed"] if c in sm]
    avg_resolution = None
    if resolved_ids:
        rows = (
            db.query(Ticket.created_at, Ticket.resolved_at)
            .filter(Ticket.resolved_at.isnot(None), Ticket.status_id.in_(resolved_ids))
            .all()
        )
        if rows:
            deltas = [(r.resolved_at - r.created_at).total_seconds() for r in rows if r.resolved_at and r.created_at]
            if deltas:
                avg_resolution = sum(deltas) / len(deltas) / 3600

    avg_response = None
    rows = db.query(Ticket.created_at, Ticket.acknowledged_at).filter(Ticket.acknowledged_at.isnot(None)).all()
    if rows:
        deltas = [(r.acknowledged_at - r.created_at).total_seconds() for r in rows if r.acknowledged_at and r.created_at]
        if deltas:
            avg_response = sum(deltas) / len(deltas) / 60

    within_sla = (
        db.query(func.count(Ticket.id))
        .filter(Ticket.resolved_at.isnot(None), Ticket.is_overdue.is_(False))
        .scalar()
        or 0
    )
    breached = db.query(func.count(Ticket.id)).filter(Ticket.is_overdue.is_(True)).scalar() or 0

    return {
        "total_tickets": total,
        "open_tickets": open_count,
        "unassigned_tickets": unassigned,
        "critical_tickets": critical,
        "overdue_tickets": overdue,
        "by_department": [{"name": n or "Unassigned", "count": c} for n, c in by_dept],
        "by_category": [{"name": n or "Uncategorized", "count": c} for n, c in by_cat],
        "workload": workload,
        "avg_response_minutes": round(avg_response, 1) if avg_response is not None else None,
        "avg_resolution_hours": round(avg_resolution, 2) if avg_resolution is not None else None,
        "sla_performance": {"within_sla": within_sla, "breached": breached},
    }


def _brief(t: Ticket) -> dict:
    return {
        "id": t.id,
        "ticket_number": t.ticket_number,
        "title": t.title,
        "status_id": t.status_id,
        "priority_id": t.priority_id,
        "assigned_to_id": t.assigned_to_id,
        "is_overdue": t.is_overdue,
        "created_at": t.created_at,
    }


@reports_router.get("/volume")
def report_volume(
    period: str = "monthly",
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("report.view")),
):
    now = datetime.now(UTC)
    if period == "daily":
        start = now - timedelta(days=14)
        fmt = func.date(Ticket.created_at)
    elif period == "weekly":
        start = now - timedelta(weeks=12)
        fmt = func.yearweek(Ticket.created_at)
    elif period == "quarterly":
        start = now - timedelta(days=365)
        fmt = func.concat(func.year(Ticket.created_at), "-Q", func.quarter(Ticket.created_at))
    elif period == "yearly":
        start = now - timedelta(days=365 * 5)
        fmt = func.year(Ticket.created_at)
    else:
        start = now - timedelta(days=365)
        fmt = func.date_format(Ticket.created_at, "%Y-%m")

    rows = (
        db.query(fmt.label("bucket"), func.count(Ticket.id))
        .filter(Ticket.created_at >= start)
        .group_by("bucket")
        .order_by("bucket")
        .all()
    )
    return {"period": period, "data": [{"bucket": str(b), "count": c} for b, c in rows]}


@reports_router.get("/categories")
def report_categories(db: Session = Depends(get_db), _: User = Depends(require_permission("report.view"))):
    rows = (
        db.query(Category.name, func.count(Ticket.id))
        .outerjoin(Ticket, Ticket.category_id == Category.id)
        .group_by(Category.name)
        .order_by(func.count(Ticket.id).desc())
        .all()
    )
    return [{"category": n, "count": c} for n, c in rows]


@reports_router.get("/staff-performance")
def report_staff(db: Session = Depends(get_db), _: User = Depends(require_permission("report.view"))):
    sm = _status_map(db)
    resolved_ids = [sm[c] for c in ["resolved", "closed"] if c in sm]
    users = db.query(User).filter(User.is_active.is_(True)).all()
    result = []
    for u in users:
        roles = {r.code for r in u.roles}
        if not roles.intersection({"technician", "support_lead", "admin"}):
            continue
        assigned = db.query(func.count(Ticket.id)).filter(Ticket.assigned_to_id == u.id).scalar() or 0
        resolved = (
            db.query(func.count(Ticket.id))
            .filter(Ticket.assigned_to_id == u.id, Ticket.status_id.in_(resolved_ids))
            .scalar()
            or 0
            if resolved_ids
            else 0
        )
        overdue = db.query(func.count(Ticket.id)).filter(Ticket.assigned_to_id == u.id, Ticket.is_overdue.is_(True)).scalar() or 0
        rows = (
            db.query(Ticket.created_at, Ticket.resolved_at)
            .filter(Ticket.assigned_to_id == u.id, Ticket.resolved_at.isnot(None))
            .all()
        )
        avg_h = None
        if rows:
            deltas = [(r.resolved_at - r.created_at).total_seconds() for r in rows if r.resolved_at and r.created_at]
            if deltas:
                avg_h = round(sum(deltas) / len(deltas) / 3600, 2)
        result.append(
            {
                "staff": u.full_name,
                "user_id": u.id,
                "assigned": assigned,
                "resolved": resolved,
                "overdue": overdue,
                "avg_resolution_hours": avg_h,
            }
        )
    return result


@reports_router.get("/departments")
def report_departments(db: Session = Depends(get_db), _: User = Depends(require_permission("report.view"))):
    rows = (
        db.query(Department.name, func.count(Ticket.id))
        .outerjoin(Ticket, Ticket.department_id == Department.id)
        .group_by(Department.name)
        .order_by(func.count(Ticket.id).desc())
        .all()
    )
    return [{"department": n or "Unassigned", "count": c} for n, c in rows]


@reports_router.get("/sla")
def report_sla(db: Session = Depends(get_db), _: User = Depends(require_permission("report.view"))):
    now = datetime.now(UTC)
    within = db.query(func.count(Ticket.id)).filter(Ticket.resolved_at.isnot(None), Ticket.is_overdue.is_(False)).scalar() or 0
    breached = db.query(func.count(Ticket.id)).filter(Ticket.is_overdue.is_(True)).scalar() or 0
    near = (
        db.query(func.count(Ticket.id))
        .filter(
            Ticket.sla_due_at.isnot(None),
            Ticket.sla_due_at > now,
            Ticket.sla_due_at <= now + timedelta(hours=2),
            Ticket.is_overdue.is_(False),
            Ticket.resolved_at.is_(None),
        )
        .scalar()
        or 0
    )
    return {"within_sla": within, "near_sla": near, "breached_sla": breached}
