from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import AccessContext, get_access_context, require_permission
from app.modules.compliance.models.compliance import ReviewCycle
from app.modules.governance.models.document import Document
from app.modules.workflow.schemas.workflow import ReviewDashOut
from app.shared.models.user import User

router = APIRouter(prefix="/reviews", tags=["reviews"])


@router.get("/dashboard", response_model=ReviewDashOut)
def review_dashboard(
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    today = date.today()
    cycles = db.query(ReviewCycle).all()
    items = []
    due_90 = due_30 = due_now = overdue = 0
    for c in cycles:
        doc = (
            db.query(Document)
            .options(joinedload(Document.department))
            .filter(Document.id == c.document_id, Document.is_deleted.is_(False))
            .first()
        )
        if not doc:
            continue
        if ctx.facility_id and doc.facility_id != ctx.facility_id and not ctx.is_admin:
            continue
        delta = (c.due_date - today).days
        state = c.state
        if c.due_date < today:
            overdue += 1
            state = "overdue"
        elif delta == 0:
            due_now += 1
        elif delta <= 30:
            due_30 += 1
        elif delta <= 90:
            due_90 += 1
        items.append(
            {
                "document_ref": doc.document_ref,
                "title": doc.title,
                "department": doc.department.name if doc.department else "",
                "due_date": str(c.due_date),
                "state": state,
            }
        )
    return ReviewDashOut(due_in_90=due_90, due_in_30=due_30, due_now=due_now, overdue=overdue, items=items)
