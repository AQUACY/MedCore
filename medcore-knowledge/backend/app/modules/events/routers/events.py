from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AccessContext, get_access_context, require_permission
from app.modules.events.schemas.event import (
    AssetOut,
    AttendeeIn,
    AttendeeOut,
    EventCreate,
    EventDetailOut,
    EventListOut,
    EventUpdate,
    UnitOut,
)
from app.modules.events.models.event import EventKind
from app.modules.events.services import events as svc
from app.shared.models.user import User
from app.shared.services.audit import write_audit

router = APIRouter(prefix="/events", tags=["events"])


def _unit(u) -> UnitOut | None:
    if not u:
        return None
    return UnitOut(id=u.id, code=u.code, name=u.name, department_id=u.department_id)


def _asset(a) -> AssetOut:
    stored = a.stored_file
    return AssetOut(
        id=a.id,
        kind=a.kind,
        title=a.title,
        notes=a.notes,
        unit_id=a.unit_id,
        unit_name=a.unit.name if a.unit else None,
        original_filename=stored.original_filename if stored else None,
        mime_type=stored.mime_type if stored else None,
        has_file=bool(a.stored_file_id),
        submitted_by=a.submitter.full_name if a.submitter else None,
        submitted_at=a.submitted_at,
    )


def _attendee(row) -> AttendeeOut:
    return AttendeeOut(
        id=row.id,
        full_name=row.full_name,
        unit_id=row.unit_id,
        unit_name=row.unit.name if row.unit else None,
        designation=row.designation,
        present=row.present,
    )


def _list_item(event) -> EventListOut:
    presentations = [a for a in (event.assets or []) if a.kind == "presentation"]
    return EventListOut(
        id=event.id,
        title=event.title,
        kind=event.kind,
        scheduled_on=event.scheduled_on,
        venue=event.venue,
        status=event.status,
        chair_name=event.chair_name,
        presentation_count=len(presentations),
        attendee_count=event.attendee_count or 0,
        unit_count=len(event.invitees or []),
    )


def _detail(event) -> EventDetailOut:
    base = _list_item(event)
    return EventDetailOut(
        **base.model_dump(),
        description=event.description,
        briefing_markdown=event.briefing_markdown,
        units=[_unit(inv.unit) for inv in event.invitees if inv.unit],
        assets=[_asset(a) for a in event.assets],
        attendance=[_attendee(r) for r in event.attendance],
    )


@router.get("/kinds")
def list_kinds(db: Session = Depends(get_db), _: User = Depends(require_permission("document.view"))):
    rows = db.query(EventKind).filter(EventKind.is_active.is_(True)).order_by(EventKind.sort_order, EventKind.name).all()
    if not rows:
        return [
            {"id": 0, "code": "morbidity", "name": "Morbidity / mortality"},
            {"id": 0, "code": "clinical_meeting", "name": "Clinical meeting"},
            {"id": 0, "code": "peer_review", "name": "Peer review"},
            {"id": 0, "code": "other", "name": "Other"},
        ]
    return [{"id": r.id, "code": r.code, "name": r.name} for r in rows]


@router.post("/kinds", status_code=201)
def create_kind(
    payload: dict,
    db: Session = Depends(get_db),
    current: User = Depends(require_permission("org.manage")),
):
    name = (payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Name is required")
    code = (payload.get("code") or name).strip().lower().replace(" ", "_")[:40]
    if db.query(EventKind).filter(EventKind.code == code).first():
        raise HTTPException(status_code=400, detail="That event kind already exists")
    row = EventKind(code=code, name=name, sort_order=int(payload.get("sort_order") or 0))
    db.add(row)
    write_audit(db, actor_user_id=current.id, action="event_kind.create", entity_type="event_kind", entity_id=code)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "code": row.code, "name": row.name}


@router.patch("/kinds/{kind_id}")
def update_kind(
    kind_id: int,
    payload: dict,
    db: Session = Depends(get_db),
    current: User = Depends(require_permission("org.manage")),
):
    row = db.query(EventKind).filter(EventKind.id == kind_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Event kind not found")
    if payload.get("name"):
        row.name = payload["name"].strip()
    if payload.get("code"):
        row.code = payload["code"].strip().lower().replace(" ", "_")[:40]
    if "is_active" in payload:
        row.is_active = bool(payload["is_active"])
    write_audit(db, actor_user_id=current.id, action="event_kind.update", entity_type="event_kind", entity_id=str(row.id))
    db.commit()
    return {"id": row.id, "code": row.code, "name": row.name, "is_active": row.is_active}


@router.delete("/kinds/{kind_id}", status_code=204)
def delete_kind(
    kind_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(require_permission("org.manage")),
):
    row = db.query(EventKind).filter(EventKind.id == kind_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Event kind not found")
    row.is_active = False
    write_audit(db, actor_user_id=current.id, action="event_kind.deactivate", entity_type="event_kind", entity_id=str(row.id))
    db.commit()


@router.get("/units", response_model=list[UnitOut])
def units(
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    return [_unit(u) for u in svc.list_units(db, ctx.facility_id)]


@router.get("", response_model=list[EventListOut])
def list_events(
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    return [_list_item(e) for e in svc.list_events(db, ctx)]


@router.post("", response_model=EventDetailOut, status_code=201)
def create_event(
    payload: EventCreate,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.create")),
):
    return _detail(svc.create_event(db, ctx, payload))


@router.get("/{event_id}", response_model=EventDetailOut)
def get_event(
    event_id: int,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    return _detail(svc._event(db, event_id, ctx))


@router.patch("/{event_id}", response_model=EventDetailOut)
def patch_event(
    event_id: int,
    payload: EventUpdate,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.create")),
):
    return _detail(svc.update_event(db, ctx, event_id, payload))


def _parse_unit_id(value: str | None) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


@router.post("/{event_id}/assets", response_model=EventDetailOut)
async def upload_asset(
    event_id: int,
    kind: str = Form("presentation"),
    title: str = Form(""),
    unit_id: str | None = Form(None),
    notes: str | None = Form(None),
    file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    return _detail(
        svc.add_asset(
            db,
            ctx,
            event_id,
            kind=kind,
            title=title,
            unit_id=_parse_unit_id(unit_id),
            notes=notes,
            upload=file,
        )
    )


@router.post("/{event_id}/attendance", response_model=EventDetailOut)
def add_attendance(
    event_id: int,
    rows: list[AttendeeIn],
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    return _detail(svc.add_attendees(db, ctx, event_id, rows))


@router.get("/{event_id}/assets/{asset_id}/file")
def download_asset(
    event_id: int,
    asset_id: int,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    path, name, mime = svc.asset_file(db, ctx, event_id, asset_id)
    return FileResponse(path, media_type=mime, filename=name)
