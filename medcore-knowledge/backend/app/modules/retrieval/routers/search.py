from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AccessContext, get_access_context, require_permission
from app.modules.retrieval.schemas.search import SearchIn, SearchOut
from app.modules.retrieval.services import search as engine
from app.shared.models.user import User

router = APIRouter(tags=["search"])


@router.post("/search", response_model=SearchOut)
def search_knowledge(
    payload: SearchIn,
    db: Session = Depends(get_db),
    ctx: AccessContext = Depends(get_access_context),
    _: User = Depends(require_permission("document.view")),
):
    return engine.search(
        db,
        ctx,
        q=payload.q,
        filters=payload.filters.model_dump(),
        include_historical=payload.include_historical,
        page=payload.page,
        page_size=payload.page_size,
    )
