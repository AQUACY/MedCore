from __future__ import annotations

from datetime import UTC, datetime

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.deps import AccessContext
from app.modules.events.models.event import Event, EventAsset, EventAttendee, EventInvitee
from app.modules.events.schemas.event import AttendeeIn, EventCreate, EventUpdate
from app.modules.retrieval.services.extract import extract
from app.modules.retrieval.services.storage import absolute_path, put_file, read_bytes
from app.shared.models.organization import ServiceUnit
from app.shared.services.audit import write_audit

settings = get_settings()
KINDS = {"presentation", "minutes", "attendance", "other"}


def _now() -> datetime:
    return datetime.now(UTC)


def list_units(db: Session, facility_id: int | None) -> list[ServiceUnit]:
    q = db.query(ServiceUnit).filter(ServiceUnit.is_active.is_(True))
    if facility_id:
        q = q.filter(ServiceUnit.facility_id == facility_id)
    return q.order_by(ServiceUnit.name).all()


def _event(db: Session, event_id: int, ctx: AccessContext) -> Event:
    event = (
        db.query(Event)
        .options(
            selectinload(Event.invitees).selectinload(EventInvitee.unit),
            selectinload(Event.assets).selectinload(EventAsset.unit),
            selectinload(Event.assets).selectinload(EventAsset.stored_file),
            selectinload(Event.assets).selectinload(EventAsset.submitter),
            selectinload(Event.attendance).selectinload(EventAttendee.unit),
        )
        .filter(Event.id == event_id)
        .first()
    )
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    if ctx.facility_id and event.facility_id != ctx.facility_id and not ctx.is_admin:
        raise HTTPException(status_code=404, detail="Event not found")
    return event


def list_events(db: Session, ctx: AccessContext) -> list[Event]:
    q = db.query(Event).options(
        selectinload(Event.invitees),
        selectinload(Event.assets),
        selectinload(Event.attendance),
    )
    if ctx.facility_id and not ctx.is_admin:
        q = q.filter(Event.facility_id == ctx.facility_id)
    return q.order_by(Event.scheduled_on.desc(), Event.id.desc()).all()


def create_event(db: Session, ctx: AccessContext, payload: EventCreate) -> Event:
    if not ctx.facility_id:
        raise HTTPException(status_code=400, detail="Your account is not attached to a facility")
    event = Event(
        facility_id=ctx.facility_id,
        title=payload.title.strip(),
        kind=payload.kind or "clinical_meeting",
        scheduled_on=payload.scheduled_on,
        venue=payload.venue,
        description=payload.description,
        chair_name=payload.chair_name,
        created_by=ctx.user_id,
        status="open",
    )
    db.add(event)
    db.flush()
    _set_invitees(db, event, payload.unit_ids)
    write_audit(db, actor_user_id=ctx.user_id, action="event.create", entity_type="event", entity_id=str(event.id))
    db.commit()
    return _event(db, event.id, ctx)


def update_event(db: Session, ctx: AccessContext, event_id: int, payload: EventUpdate) -> Event:
    event = _event(db, event_id, ctx)
    data = payload.model_dump(exclude_unset=True)
    unit_ids = data.pop("unit_ids", None)
    for key, value in data.items():
        setattr(event, key, value)
    if unit_ids is not None:
        db.query(EventInvitee).filter(EventInvitee.event_id == event.id).delete()
        _set_invitees(db, event, unit_ids)
    write_audit(db, actor_user_id=ctx.user_id, action="event.update", entity_type="event", entity_id=str(event.id))
    refresh_counts(db, event)
    db.commit()
    return _event(db, event.id, ctx)


def _set_invitees(db: Session, event: Event, unit_ids: list[int]) -> None:
    for uid in unit_ids or []:
        unit = db.query(ServiceUnit).filter(ServiceUnit.id == uid).first()
        if unit:
            db.add(EventInvitee(event_id=event.id, unit_id=unit.id))


def add_asset(
    db: Session,
    ctx: AccessContext,
    event_id: int,
    *,
    kind: str,
    title: str,
    unit_id: int | None,
    notes: str | None,
    upload: UploadFile | None,
) -> Event:
    event = _event(db, event_id, ctx)
    kind = (kind or "presentation").lower()
    if kind not in KINDS:
        kind = "other"
    stored = None
    extracted = None
    if upload is not None:
        data = upload.file.read()
        max_bytes = settings.max_upload_size_mb * 1024 * 1024
        if len(data) > max_bytes:
            raise HTTPException(status_code=413, detail=f"File exceeds {settings.max_upload_size_mb} MB")
        stored = put_file(
            db,
            facility_id=event.facility_id,
            user_id=ctx.user_id,
            data=data,
            filename=upload.filename,
            declared_mime=upload.content_type,
        )
        try:
            result = extract(data, stored.mime_type, None)
            extracted = (result.text or None)
            if extracted and len(extracted) > 60000:
                extracted = extracted[:60000]
            if kind == "attendance" and result.tables:
                _ingest_attendance_table(db, event, result.tables[0].rows, unit_id)
        except Exception:
            extracted = None
    asset = EventAsset(
        event_id=event.id,
        unit_id=unit_id,
        kind=kind,
        title=title.strip() or (upload.filename if upload else "Submission"),
        notes=notes,
        stored_file_id=stored.id if stored else None,
        extracted_text=extracted,
        submitted_by=ctx.user_id,
        submitted_at=_now(),
    )
    db.add(asset)
    db.flush()
    refresh_counts(db, event)
    write_audit(db, actor_user_id=ctx.user_id, action="event.upload", entity_type="event", entity_id=str(event.id))
    db.commit()
    return _event(db, event.id, ctx)


def add_attendees(db: Session, ctx: AccessContext, event_id: int, rows: list[AttendeeIn]) -> Event:
    event = _event(db, event_id, ctx)
    for row in rows:
        db.add(
            EventAttendee(
                event_id=event.id,
                full_name=row.full_name.strip(),
                unit_id=row.unit_id,
                designation=row.designation,
                present=row.present,
            )
        )
    db.flush()
    refresh_counts(db, event)
    db.commit()
    return _event(db, event.id, ctx)


def _ingest_attendance_table(db: Session, event: Event, rows: list[list[str]], unit_id: int | None) -> None:
    start = 1 if rows and any("name" in (c or "").lower() for c in rows[0]) else 0
    for row in rows[start:]:
        name = next((c for c in row if c and c.strip()), None)
        if not name:
            continue
        db.add(EventAttendee(event_id=event.id, full_name=name.strip()[:200], unit_id=unit_id, present=True))
    db.flush()
    event.attendee_count = db.query(EventAttendee).filter(EventAttendee.event_id == event.id, EventAttendee.present.is_(True)).count()


def refresh_counts(db: Session, event: Event) -> None:
    named = db.query(EventAttendee).filter(EventAttendee.event_id == event.id, EventAttendee.present.is_(True)).count()
    if named:
        event.attendee_count = named


def asset_file(db: Session, ctx: AccessContext, event_id: int, asset_id: int) -> tuple[str, str, str]:
    event = _event(db, event_id, ctx)
    asset = next((a for a in event.assets if a.id == asset_id), None)
    if not asset or not asset.stored_file:
        raise HTTPException(status_code=404, detail="File not found")
    path = absolute_path(asset.stored_file.storage_key)
    if not path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    name = asset.stored_file.original_filename or asset.title
    return str(path), name, asset.stored_file.mime_type


def extract_text_for_stored(stored_id: int, db: Session) -> str:
    from app.modules.governance.models.document import StoredFile

    stored = db.query(StoredFile).filter(StoredFile.id == stored_id).first()
    if not stored:
        return ""
    try:
        data = read_bytes(stored.storage_key)
    except OSError:
        return ""
    return extract(data, stored.mime_type, None).text or ""
