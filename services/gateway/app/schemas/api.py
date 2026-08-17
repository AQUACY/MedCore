from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RoleOut(BaseModel):
    code: str
    name: str

    model_config = {"from_attributes": True}


class UserOut(BaseModel):
    id: int
    email: str
    username: str
    full_name: str
    staff_id: str | None = None
    department_id: int | None = None
    roles: list[RoleOut] = []
    permissions: list[str] = []

    model_config = {"from_attributes": True}


class PendingAction(BaseModel):
    action_id: str
    tool: str
    summary: str
    kind: str = "write"
    label: str | None = None


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None
    confirm_action_id: str | None = None
    cancel_action_id: str | None = None
    focus_system: str | None = Field(default=None, max_length=40)


class LinkedConversation(BaseModel):
    id: str
    title: str


class ChatResponse(BaseModel):
    ok: bool
    content: str | None = None
    error: str | None = None
    source_system: str | None = None
    tool_used: str | None = None
    actions: list[str] = []
    conversation_id: str | None = None
    requires_confirmation: bool = False
    pending_action: PendingAction | None = None
    model: str | None = None
    open_conversation_id: str | None = None
    linked_conversations: list[LinkedConversation] = []
    parent_conversation_id: str | None = None


class ConversationItem(BaseModel):
    id: str
    title: str
    updated_at: str | None = None


class ConversationGroup(BaseModel):
    label: str
    items: list[ConversationItem]


class StoredChatMessage(BaseModel):
    id: str
    role: str
    content: str
    meta: str | None = None
    actions: list[str] = []
    requires_confirmation: bool = False
    pending_action_id: str | None = None
    pending_kind: str | None = None
    pending_label: str | None = None
    created_at: str | None = None


class ConversationDetail(BaseModel):
    id: str
    title: str
    messages: list[StoredChatMessage] = []
    parent_conversation_id: str | None = None
    linked_conversations: list[LinkedConversation] = []
    workspace_kind: str | None = None


class CapabilityOut(BaseModel):
    name: str
    description: str
    kind: str
    required_permissions: list[str] = []


class SystemOut(BaseModel):
    system_id: str
    name: str
    short: str
    status: str
    description: str | None = None
    accent: str = "#0f766e"
    capabilities: list[str] = []
    base_url: str | None = None
    placeholder: str | None = None
    hint: str | None = None
    connector_ready: bool = False


class SystemUpdate(BaseModel):
    base_url: str = Field(default="", max_length=255)


class BrainUpdate(BaseModel):
    base_url: str | None = Field(default=None, max_length=255)
    model: str | None = Field(default=None, max_length=120)


class BrainLoaded(BaseModel):
    name: str | None = None
    processor: str
    size_vram: int = 0


class BrainOut(BaseModel):
    base_url: str
    model: str
    status: str
    models: list[str] = []
    loaded: list[BrainLoaded] = []
    processor: str = "offline"
    gpu_hint: str = ""
    reboot_steps: list[str] = []
