from __future__ import annotations

import re

from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.core.deps import AccessContext
from app.modules.events.models.event import EventAsset, EventAttendee, EventInvitee
from app.shared.models.organization import Department, ServiceUnit
from app.shared.schemas.organization import UnitCreate, UnitOut, UnitUpdate
from app.shared.services.audit import write_audit


def _code_from(name: str, code: str | None) -> str:
    raw = (code or "").strip().upper()
    if not raw:
        parts = re.findall(r"[A-Za-z0-9]+", name)
        raw = "".join(p[0] for p in parts) if len(parts) > 1 else (parts[0][:10] if parts else "UNIT")
        raw = raw.upper()
    raw = re.sub(r"[^A-Z0-9]", "", raw)[:50]
    return raw or "UNIT"


def _out(unit: ServiceUnit) -> UnitOut:
    dept = unit.department.name if getattr(unit, "department", None) else None
    return UnitOut(
        id=unit.id,
        facility_id=unit.facility_id,
        department_id=unit.department_id,
        department_name=dept,
        code=unit.code,
        name=unit.name,
        is_active=unit.is_active,
    )


def _facility_id(ctx: AccessContext) -> int:
    if ctx.facility_id:
        return ctx.facility_id
    raise HTTPException(status_code=400, detail="Your account is not attached to a facility")


def _get(db: Session, unit_id: int, ctx: AccessContext) -> ServiceUnit:
    unit = db.query(ServiceUnit).options(joinedload(ServiceUnit.department)).filter(ServiceUnit.id == unit_id).first()
    if not unit:
        raise HTTPException(status_code=404, detail="Unit not found")
    if ctx.facility_id and unit.facility_id != ctx.facility_id and not ctx.is_admin:
        raise HTTPException(status_code=404, detail="Unit not found")
    return unit


def _code_taken(db: Session, facility_id: int, code: str, exclude_id: int | None = None) -> bool:
    q = db.query(ServiceUnit).filter(ServiceUnit.facility_id == facility_id, ServiceUnit.code == code)
    if exclude_id:
        q = q.filter(ServiceUnit.id != exclude_id)
    return q.first() is not None


def list_units(db: Session, ctx: AccessContext, *, include_inactive: bool = False) -> list[UnitOut]:
    q = db.query(ServiceUnit).options(joinedload(ServiceUnit.department))
    if ctx.facility_id and not ctx.is_admin:
        q = q.filter(ServiceUnit.facility_id == ctx.facility_id)
    if not include_inactive:
        q = q.filter(ServiceUnit.is_active.is_(True))
    return [_out(u) for u in q.order_by(ServiceUnit.name).all()]


def create_unit(db: Session, ctx: AccessContext, payload: UnitCreate) -> UnitOut:
    facility_id = _facility_id(ctx)
    name = payload.name.strip()
    code = _code_from(name, payload.code)
    if _code_taken(db, facility_id, code):
        raise HTTPException(status_code=400, detail=f"A unit with code {code} already exists")
    if payload.department_id:
        dept = db.query(Department).filter(Department.id == payload.department_id).first()
        if not dept or dept.facility_id != facility_id:
            raise HTTPException(status_code=400, detail="Department not found")
    unit = ServiceUnit(
        facility_id=facility_id,
        department_id=payload.department_id,
        code=code,
        name=name,
        is_active=True,
    )
    db.add(unit)
    db.flush()
    write_audit(db, actor_user_id=ctx.user_id, action="unit.create", entity_type="service_unit", entity_id=str(unit.id))
    db.commit()
    return _out(_get(db, unit.id, ctx))


def update_unit(db: Session, ctx: AccessContext, unit_id: int, payload: UnitUpdate) -> UnitOut:
    unit = _get(db, unit_id, ctx)
    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"]:
        unit.name = data["name"].strip()
    if "code" in data:
        code = _code_from(unit.name, data["code"])
        if _code_taken(db, unit.facility_id, code, exclude_id=unit.id):
            raise HTTPException(status_code=400, detail=f"A unit with code {code} already exists")
        unit.code = code
    if "department_id" in data:
        dept_id = data["department_id"]
        if dept_id:
            dept = db.query(Department).filter(Department.id == dept_id).first()
            if not dept or dept.facility_id != unit.facility_id:
                raise HTTPException(status_code=400, detail="Department not found")
        unit.department_id = dept_id
    if "is_active" in data and data["is_active"] is not None:
        unit.is_active = data["is_active"]
    write_audit(db, actor_user_id=ctx.user_id, action="unit.update", entity_type="service_unit", entity_id=str(unit.id))
    db.commit()
    return _out(_get(db, unit.id, ctx))


def delete_unit(db: Session, ctx: AccessContext, unit_id: int) -> None:
    unit = _get(db, unit_id, ctx)
    db.query(EventInvitee).filter(EventInvitee.unit_id == unit.id).delete()
    db.query(EventAsset).filter(EventAsset.unit_id == unit.id).update({EventAsset.unit_id: None})
    db.query(EventAttendee).filter(EventAttendee.unit_id == unit.id).update({EventAttendee.unit_id: None})
    write_audit(db, actor_user_id=ctx.user_id, action="unit.delete", entity_type="service_unit", entity_id=str(unit.id))
    db.delete(unit)
    db.commit()
