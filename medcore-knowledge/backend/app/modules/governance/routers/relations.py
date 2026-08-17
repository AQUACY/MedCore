from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AccessContext, get_access_context, require_permission
from app.modules.governance.services import relations as svc
from app.shared.models.user import User

router = APIRouter(prefix="/documents", tags=["relationships"])


class RelateIn(BaseModel):
    to_ref: str
    type_code: str
    note: str | None = None


@router.get("/{ref}/related")
def related(
    ref: str,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    return svc.list_related(db, ctx, ref)


@router.post("/{ref}/related")
def add_related(
    ref: str,
    payload: RelateIn,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.relate")),
):
    return svc.add_related(db, ctx, ref, to_ref=payload.to_ref, type_code=payload.type_code, note=payload.note)


@router.delete("/{ref}/related/{rel_id}")
def remove_related(
    ref: str,
    rel_id: int,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.relate")),
):
    return svc.remove_related(db, ctx, ref, rel_id)
