from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AccessContext, get_access_context, require_permission
from app.modules.compliance.services import notices as svc
from app.shared.models.user import User

router = APIRouter(tags=["notices"])


@router.get("/notices")
def my_notices(
    unread: bool = False,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    return svc.list_notices(db, ctx, unread_only=unread)


@router.post("/notices/{notice_id}/read")
def read_notice(
    notice_id: int,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    return svc.mark_read(db, ctx, notice_id)
