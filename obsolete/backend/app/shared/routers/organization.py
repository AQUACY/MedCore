from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_permission
from app.shared.models import AuditLog, Department, Location, Notification, SupportTeam, User
from app.shared.schemas.organization import (
    AuditLogOut,
    DepartmentCreate,
    DepartmentOut,
    DepartmentUpdate,
    LocationCreate,
    LocationOut,
    LocationUpdate,
    NotificationOut,
    SupportTeamCreate,
    SupportTeamOut,
    SupportTeamUpdate,
)

org_router = APIRouter(tags=["organization"])


@org_router.get("/departments", response_model=list[DepartmentOut])
def list_departments(db: Session = Depends(get_db), _: User = Depends(require_permission("ticket.create", "org.manage"))):
    return db.query(Department).order_by(Department.name).all()


@org_router.post("/departments", response_model=DepartmentOut, status_code=201)
def create_department(
    payload: DepartmentCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("org.manage")),
):
    if db.query(Department).filter(Department.code == payload.code).first():
        raise HTTPException(status_code=400, detail="Department code exists")
    dept = Department(**payload.model_dump())
    db.add(dept)
    db.commit()
    db.refresh(dept)
    return dept


@org_router.patch("/departments/{dept_id}", response_model=DepartmentOut)
def update_department(
    dept_id: int,
    payload: DepartmentUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("org.manage")),
):
    dept = db.query(Department).filter(Department.id == dept_id).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(dept, k, v)
    db.commit()
    db.refresh(dept)
    return dept


@org_router.get("/locations", response_model=list[LocationOut])
def list_locations(db: Session = Depends(get_db), _: User = Depends(require_permission("ticket.create", "org.manage"))):
    return db.query(Location).order_by(Location.name).all()


@org_router.post("/locations", response_model=LocationOut, status_code=201)
def create_location(
    payload: LocationCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("org.manage")),
):
    loc = Location(**payload.model_dump())
    db.add(loc)
    db.commit()
    db.refresh(loc)
    return loc


@org_router.patch("/locations/{loc_id}", response_model=LocationOut)
def update_location(
    loc_id: int,
    payload: LocationUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("org.manage")),
):
    loc = db.query(Location).filter(Location.id == loc_id).first()
    if not loc:
        raise HTTPException(status_code=404, detail="Not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(loc, k, v)
    db.commit()
    db.refresh(loc)
    return loc


@org_router.get("/teams", response_model=list[SupportTeamOut])
def list_teams(db: Session = Depends(get_db), _: User = Depends(require_permission("ticket.assign", "org.manage"))):
    teams = db.query(SupportTeam).all()
    return [
        SupportTeamOut(
            id=t.id,
            code=t.code,
            name=t.name,
            description=t.description,
            department_id=t.department_id,
            is_active=t.is_active,
            member_ids=[m.id for m in t.members],
        )
        for t in teams
    ]


@org_router.post("/teams", response_model=SupportTeamOut, status_code=201)
def create_team(
    payload: SupportTeamCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("org.manage")),
):
    members = db.query(User).filter(User.id.in_(payload.member_ids)).all() if payload.member_ids else []
    team = SupportTeam(
        code=payload.code,
        name=payload.name,
        description=payload.description,
        department_id=payload.department_id,
        is_active=payload.is_active,
        members=members,
    )
    db.add(team)
    db.commit()
    db.refresh(team)
    return SupportTeamOut(
        id=team.id,
        code=team.code,
        name=team.name,
        description=team.description,
        department_id=team.department_id,
        is_active=team.is_active,
        member_ids=[m.id for m in team.members],
    )


@org_router.patch("/teams/{team_id}", response_model=SupportTeamOut)
def update_team(
    team_id: int,
    payload: SupportTeamUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("org.manage")),
):
    team = db.query(SupportTeam).filter(SupportTeam.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Not found")
    data = payload.model_dump(exclude_unset=True)
    member_ids = data.pop("member_ids", None)
    for k, v in data.items():
        setattr(team, k, v)
    if member_ids is not None:
        team.members = db.query(User).filter(User.id.in_(member_ids)).all()
    db.commit()
    db.refresh(team)
    return SupportTeamOut(
        id=team.id,
        code=team.code,
        name=team.name,
        description=team.description,
        department_id=team.department_id,
        is_active=team.is_active,
        member_ids=[m.id for m in team.members],
    )


notify_router = APIRouter(prefix="/notifications", tags=["notifications"])


@notify_router.get("", response_model=list[NotificationOut])
def list_notifications(user: User = Depends(require_permission("ticket.view_own")), db: Session = Depends(get_db)):
    return (
        db.query(Notification)
        .filter(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .limit(100)
        .all()
    )


@notify_router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_read(notification_id: int, user: User = Depends(require_permission("ticket.view_own")), db: Session = Depends(get_db)):
    n = db.query(Notification).filter(Notification.id == notification_id, Notification.user_id == user.id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Not found")
    n.is_read = True
    db.commit()
    db.refresh(n)
    return n


@notify_router.post("/read-all")
def mark_all_read(user: User = Depends(require_permission("ticket.view_own")), db: Session = Depends(get_db)):
    db.query(Notification).filter(Notification.user_id == user.id, Notification.is_read.is_(False)).update(
        {"is_read": True}
    )
    db.commit()
    return {"ok": True}


audit_router = APIRouter(prefix="/audit-logs", tags=["audit"])


@audit_router.get("", response_model=list[AuditLogOut])
def list_audit(
    ticket_id: int | None = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("audit.view")),
):
    q = db.query(AuditLog)
    if ticket_id:
        q = q.filter(AuditLog.ticket_id == ticket_id)
    return q.order_by(AuditLog.created_at.desc()).offset(skip).limit(limit).all()
