from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.modules.governance.models.taxonomy import Classification, DocumentType, RelationshipType
from app.shared.models.user import User

router = APIRouter(prefix="/lookups", tags=["lookups"])


@router.get("/document-types")
def document_types(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.query(DocumentType).filter(DocumentType.is_active.is_(True)).order_by(DocumentType.name).all()
    return [{"id": r.id, "code": r.code, "name": r.name, "default_review_period_months": r.default_review_period_months} for r in rows]


@router.get("/classifications")
def classifications(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.query(Classification).filter(Classification.is_active.is_(True)).order_by(Classification.level).all()
    return [{"id": r.id, "code": r.code, "name": r.name, "level": r.level} for r in rows]


@router.get("/relationship-types")
def relationship_types(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.query(RelationshipType).filter(RelationshipType.is_active.is_(True)).order_by(RelationshipType.name).all()
    return [{"id": r.id, "code": r.code, "name": r.name, "inverse_code": r.inverse_code} for r in rows]
