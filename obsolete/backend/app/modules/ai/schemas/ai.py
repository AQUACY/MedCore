from pydantic import BaseModel, Field


class AIChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    module: str = "ticketing"
    context_id: int | str | None = None
    conversation_id: int | None = None
    channel: str = "support"  # support | public_pre_ticket | agent


class AITicketActionRequest(BaseModel):
    ticket_id: int
    message: str | None = None
    conversation_id: int | None = None


class AICreateTicketFromChatRequest(BaseModel):
    conversation_id: int | None = None
    requester_name: str = Field(min_length=2, max_length=200)
    department_id: int
    category_id: int | None = None
    priority_id: int | None = None
    location_id: int | None = None
    contact_phone: str | None = None
    contact_email: str | None = None
    title: str | None = Field(default=None, max_length=255)
    description: str | None = None
    extras: str | None = Field(default=None, max_length=2000)


class AISource(BaseModel):
    type: str
    id: str
    label: str


class AIResponse(BaseModel):
    ok: bool
    content: str | None = None
    error: str | None = None
    model: str | None = None
    duration_ms: int | None = None
    conversation_id: int | None = None
    sources: list[AISource] = []
    disclaimer: str | None = None
    suggest_create_ticket: bool = False
    offer_create_ticket: bool = False
    tool_used: str | None = None
    ticket_number: str | None = None
    access_pin: str | None = None
    ticket_id: int | None = None
