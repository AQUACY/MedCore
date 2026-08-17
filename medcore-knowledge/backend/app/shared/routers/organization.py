from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AccessContext, get_access_context, get_current_user, require_permission
from app.shared.models.organization import Department, Facility
from app.shared.models.user import User
from app.shared.schemas.organization import (
    DepartmentCreate,
    DepartmentOut,
    DepartmentUpdate,
    FacilityOut,
    FacilityUpdate,
    UnitCreate,
    UnitOut,
    UnitUpdate,
)
from app.shared.services import units as unit_svc
from app.shared.services.audit import write_audit

org_router = APIRouter(tags=["organization"])


@org_router.get("/facilities", response_model=list[FacilityOut])
def list_facilities(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return db.query(Facility).order_by(Facility.name).all()


@org_router.patch("/facilities/{facility_id}", response_model=FacilityOut)
def update_facility(
    facility_id: int,
    payload: FacilityUpdate,
    db: Session = Depends(get_db),
    current: User = Depends(require_permission("org.manage")),
):
    facility = db.query(Facility).filter(Facility.id == facility_id).first()
    if not facility:
        raise HTTPException(status_code=404, detail="Facility not found")
    data = payload.model_dump(exclude_unset=True)
    if "document_prefix" in data and data["document_prefix"]:
        data["document_prefix"] = data["document_prefix"].strip().upper()
    for key, value in data.items():
        setattr(facility, key, value)
    write_audit(
        db,
        actor_user_id=current.id,
        action="facility.update",
        entity_type="facility",
        entity_id=str(facility.id),
        context=data,
    )
    db.commit()
    db.refresh(facility)
    return facility


@org_router.get("/departments", response_model=list[DepartmentOut])
def list_departments(
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(get_current_user),
):
    q = db.query(Department)
    if not include_inactive or not ctx.has("org.manage"):
        q = q.filter(Department.is_active.is_(True))
    if not ctx.is_admin and not ctx.has("org.manage") and ctx.department_id:
        q = q.filter(Department.id == ctx.department_id)
    return q.order_by(Department.name).all()


@org_router.post("/departments", response_model=DepartmentOut, status_code=201)
def create_department(
    payload: DepartmentCreate,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    current: User = Depends(require_permission("org.manage")),
):
    facility = db.query(Facility).filter(Facility.id == ctx.facility_id).first() if ctx.facility_id else db.query(Facility).first()
    if not facility:
        raise HTTPException(status_code=400, detail="No facility to attach this department to")
    code = (payload.code or payload.name[:8]).strip().upper().replace(" ", "")
    if db.query(Department).filter(Department.facility_id == facility.id, Department.code == code).first():
        raise HTTPException(status_code=400, detail="A department with that code already exists")
    row = Department(
        facility_id=facility.id,
        code=code,
        name=payload.name.strip(),
        description=payload.description,
        head_user_id=payload.head_user_id,
        approver_user_id=payload.approver_user_id,
    )
    db.add(row)
    write_audit(db, actor_user_id=current.id, action="department.create", entity_type="department", entity_id=code)
    db.commit()
    db.refresh(row)
    return row


@org_router.delete("/departments/{department_id}", status_code=204)
def delete_department(
    department_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(require_permission("org.manage")),
):
    department = db.query(Department).filter(Department.id == department_id).first()
    if not department:
        raise HTTPException(status_code=404, detail="Department not found")
    department.is_active = False
    write_audit(db, actor_user_id=current.id, action="department.deactivate", entity_type="department", entity_id=str(department.id))
    db.commit()


@org_router.patch("/departments/{department_id}", response_model=DepartmentOut)
def update_department(
    department_id: int,
    payload: DepartmentUpdate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
    ctx: AccessContext = Depends(get_access_context),
):
    department = db.query(Department).filter(Department.id == department_id).first()
    if not department:
        raise HTTPException(status_code=404, detail="Department not found")
    is_head = department.head_user_id == current.id
    if not ctx.has("org.manage") and not is_head:
        raise HTTPException(status_code=403, detail="Only the department head or an admin can update this department")
    data = payload.model_dump(exclude_unset=True)
    if is_head and not ctx.has("org.manage"):
        allowed = {"approver_user_id", "description"}
        data = {k: v for k, v in data.items() if k in allowed}
    for key, value in data.items():
        setattr(department, key, value)
    write_audit(
        db,
        actor_user_id=current.id,
        action="department.update",
        entity_type="department",
        entity_id=str(department.id),
        context=data,
    )
    db.commit()
    db.refresh(department)
    return department


@org_router.get("/units", response_model=list[UnitOut])
def list_units(
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(get_current_user),
):
    admin = ctx.has("org.manage")
    return unit_svc.list_units(db, ctx, include_inactive=include_inactive and admin)


@org_router.post("/units", response_model=UnitOut, status_code=201)
def create_unit(
    payload: UnitCreate,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("org.manage")),
):
    return unit_svc.create_unit(db, ctx, payload)


@org_router.patch("/units/{unit_id}", response_model=UnitOut)
def update_unit(
    unit_id: int,
    payload: UnitUpdate,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("org.manage")),
):
    return unit_svc.update_unit(db, ctx, unit_id, payload)


@org_router.delete("/units/{unit_id}", status_code=204)
def delete_unit(
    unit_id: int,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("org.manage")),
):
    unit_svc.delete_unit(db, ctx, unit_id)
