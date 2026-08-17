from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_permission
from app.models.identity import User
from app.schemas.api import ConversationDetail, ConversationGroup, StoredChatMessage
from app.services import claims_workspace as workspaces
from app.services import conversations

router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])


@router.get("", response_model=list[ConversationGroup])
def list_conversations(
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ai.use")),
):
    return conversations.grouped_for_user(db, user.id)


@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ai.use")),
):
    row = conversations.get_for_user(db, user.id, conversation_id)
    if not row:
        raise HTTPException(status_code=404, detail="Conversation not found")
    conversations.hydrate_memory(db, user.id, conversation_id)
    ws = workspaces.workspace_of(row)
    return ConversationDetail(
        id=row.id,
        title=row.title,
        messages=[StoredChatMessage(**conversations.serialize_message(m)) for m in row.messages],
        parent_conversation_id=row.parent_conversation_id,
        linked_conversations=workspaces.linked_for(row),
        workspace_kind=ws.get("kind"),
    )


@router.delete("/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ai.use")),
):
    if not conversations.delete_for_user(db, user.id, conversation_id):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"ok": True}
