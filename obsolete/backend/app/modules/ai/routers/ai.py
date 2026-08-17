from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import get_user_permissions, require_permission
from app.core.security import safe_decode_token
from app.modules.ai.schemas.ai import (
    AIChatRequest,
    AICreateTicketFromChatRequest,
    AIResponse,
    AITicketActionRequest,
)
from app.modules.ai.services.ai_service import AIService
from app.shared.models.user import Role, User

ai_router = APIRouter(prefix="/ai", tags=["medcore-ai"])
optional_bearer = HTTPBearer(auto_error=False)
ai_service = AIService()


def _optional_user(
    db: Session = Depends(get_db),
    creds: HTTPAuthorizationCredentials | None = Depends(optional_bearer),
) -> User | None:
    if not creds:
        return None
    payload = safe_decode_token(creds.credentials)
    if not payload or payload.get("type") != "access" or not payload.get("sub"):
        return None
    return (
        db.query(User)
        .options(joinedload(User.roles).joinedload(Role.permissions))
        .filter(User.id == int(payload["sub"]), User.is_active.is_(True))
        .first()
    )


def _pack(result: dict) -> AIResponse:
    return AIResponse(
        ok=bool(result.get("ok")),
        content=result.get("content"),
        error=result.get("error"),
        model=result.get("model"),
        duration_ms=result.get("duration_ms"),
        conversation_id=result.get("conversation_id"),
        sources=result.get("sources") or [],
        disclaimer=result.get("disclaimer"),
        suggest_create_ticket=bool(result.get("suggest_create_ticket")),
        offer_create_ticket=bool(result.get("offer_create_ticket")),
        tool_used=result.get("tool_used"),
        ticket_number=result.get("ticket_number"),
        access_pin=result.get("access_pin"),
        ticket_id=result.get("ticket_id"),
    )


@ai_router.get("/health")
async def ai_health():
    return await ai_service.health()


@ai_router.post("/chat", response_model=AIResponse)
async def ai_chat(
    payload: AIChatRequest,
    db: Session = Depends(get_db),
    user: User | None = Depends(_optional_user),
):
    is_pre_ticket = payload.channel == "public_pre_ticket"
    is_agent = payload.channel == "agent" or (
        payload.module == "ticketing" and payload.context_id is None and not is_pre_ticket
    )

    if is_pre_ticket:
        pass
    elif is_agent:
        if user is None:
            raise HTTPException(status_code=401, detail="Authentication required")
        perms = get_user_permissions(user)
        if not perms.intersection(
            {
                "ai.use",
                "ticket.view_assigned",
                "ticket.view_team",
                "ticket.view_all",
                "ticket.update_status",
            }
        ):
            raise HTTPException(status_code=403, detail="AI access denied")
    else:
        if user is None:
            raise HTTPException(status_code=401, detail="Authentication required")
        perms = get_user_permissions(user)
        if not perms.intersection(
            {
                "ai.use",
                "ticket.view_assigned",
                "ticket.view_team",
                "ticket.view_all",
                "ticket.update_status",
            }
        ):
            raise HTTPException(status_code=403, detail="AI access denied")

    channel = "public_pre_ticket" if is_pre_ticket else ("agent" if is_agent else payload.channel)
    result = await ai_service.chat(
        db,
        user=user,
        message=payload.message,
        module=payload.module,
        context_id=payload.context_id,
        conversation_id=payload.conversation_id,
        channel=channel,
    )
    return _pack(result)


@ai_router.post("/create-ticket-from-chat", response_model=AIResponse)
async def ai_create_ticket_from_chat(
    payload: AICreateTicketFromChatRequest,
    db: Session = Depends(get_db),
):
    """Guest (or anyone) can turn a MedCore AI chat into a public ticket + PIN."""
    result = await ai_service.create_ticket_from_chat(
        db,
        conversation_id=payload.conversation_id,
        requester_name=payload.requester_name,
        department_id=payload.department_id,
        category_id=payload.category_id,
        priority_id=payload.priority_id,
        location_id=payload.location_id,
        contact_phone=payload.contact_phone,
        contact_email=payload.contact_email,
        title=payload.title,
        description=payload.description,
        extras=payload.extras,
    )
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("error") or "Could not create ticket")
    return _pack(result)


@ai_router.post("/analyze", response_model=AIResponse)
async def ai_analyze(
    payload: AITicketActionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(
        require_permission("ai.use", "ticket.view_assigned", "ticket.view_team", "ticket.view_all", "ticket.update_status")
    ),
):
    return _pack(await ai_service.ticket_action(db, user=user, action="analyze", ticket_id=payload.ticket_id))


@ai_router.post("/summarize", response_model=AIResponse)
async def ai_summarize(
    payload: AITicketActionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(
        require_permission("ai.use", "ticket.view_assigned", "ticket.view_team", "ticket.view_all", "ticket.update_status")
    ),
):
    return _pack(await ai_service.ticket_action(db, user=user, action="summarize", ticket_id=payload.ticket_id))


@ai_router.post("/suggest", response_model=AIResponse)
async def ai_suggest(
    payload: AITicketActionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(
        require_permission("ai.use", "ticket.view_assigned", "ticket.view_team", "ticket.view_all", "ticket.update_status")
    ),
):
    return _pack(await ai_service.ticket_action(db, user=user, action="suggest", ticket_id=payload.ticket_id))


@ai_router.post("/generate-response", response_model=AIResponse)
async def ai_generate_response(
    payload: AITicketActionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("ai.use", "ticket.comment", "ticket.update_status")),
):
    return _pack(
        await ai_service.ticket_action(
            db,
            user=user,
            action="generate_response",
            ticket_id=payload.ticket_id,
            message=payload.message,
        )
    )
