from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CategoryCreate(BaseModel):
    code: str
    name: str
    description: str | None = None
    sort_order: int = 0
    is_active: bool = True


class CategoryUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    sort_order: int | None = None
    is_active: bool | None = None


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    description: str | None
    sort_order: int
    is_active: bool


class SubcategoryCreate(BaseModel):
    category_id: int
    code: str
    name: str
    description: str | None = None
    sort_order: int = 0
    is_active: bool = True


class SubcategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int
    code: str
    name: str
    description: str | None
    sort_order: int
    is_active: bool


class PriorityCreate(BaseModel):
    code: str
    name: str
    description: str | None = None
    level: int = 0
    color: str = "#64748b"
    is_active: bool = True


class PriorityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    description: str | None
    level: int
    color: str
    is_active: bool


class SlaRuleCreate(BaseModel):
    priority_id: int
    acknowledge_minutes: int = 30
    resolve_minutes: int = 480
    is_active: bool = True


class SlaRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    priority_id: int
    acknowledge_minutes: int
    resolve_minutes: int
    is_active: bool


class EscalationRuleCreate(BaseModel):
    name: str
    priority_id: int | None = None
    trigger_type: str
    threshold_minutes: int
    escalate_to_role: str = "support_lead"
    is_active: bool = True


class EscalationRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    priority_id: int | None
    trigger_type: str
    threshold_minutes: int
    escalate_to_role: str
    is_active: bool


class TicketStatusOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    sort_order: int
    is_terminal: bool


class TicketCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=5)
    category_id: int
    subcategory_id: int | None = None
    department_id: int | None = None
    location_id: int | None = None
    priority_id: int
    contact_phone: str | None = None
    contact_email: str | None = None
    requester_name: str | None = None


class PublicTicketCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=5)
    category_id: int
    subcategory_id: int | None = None
    department_id: int
    location_id: int | None = None
    priority_id: int
    requester_name: str = Field(min_length=2, max_length=200)
    contact_phone: str | None = None
    contact_email: str | None = None


class PublicTicketLookup(BaseModel):
    ticket_number: str = Field(min_length=3, max_length=50)
    access_pin: str = Field(min_length=4, max_length=12)


class PublicTicketComment(BaseModel):
    ticket_number: str
    access_pin: str
    body: str = Field(min_length=1)


class PublicTicketAction(BaseModel):
    ticket_number: str
    access_pin: str
    reason: str | None = None


class TicketAssign(BaseModel):
    assigned_to_id: int | None = None
    assigned_team_id: int | None = None
    reassignment_reason: str | None = None


class TicketStatusChange(BaseModel):
    status_code: str
    note: str | None = None


class TicketResolve(BaseModel):
    resolution_note: str = Field(min_length=5)


class TicketReopen(BaseModel):
    reason: str = Field(min_length=3)


class TicketCommentCreate(BaseModel):
    body: str = Field(min_length=1)
    is_internal: bool = False


class TicketCommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_id: int
    author_id: int | None = None
    author_name: str | None = None
    body: str
    is_internal: bool
    created_at: datetime


class TicketAttachmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_id: int
    filename: str
    content_type: str
    size_bytes: int
    uploaded_by_id: int
    created_at: datetime


class TicketAssignmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    assigned_by_id: int
    assigned_to_id: int | None
    assigned_team_id: int | None
    accepted_at: datetime | None
    reassignment_reason: str | None
    is_current: bool
    created_at: datetime


class TicketStatusHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    from_status_code: str | None = None
    to_status_code: str | None = None
    changed_by_id: int | None = None
    note: str | None
    created_at: datetime


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ticket_number: str
    title: str
    description: str
    category_id: int
    subcategory_id: int | None
    department_id: int | None
    location_id: int | None
    priority_id: int
    status_id: int
    status_code: str | None = None
    status_name: str | None = None
    priority_code: str | None = None
    priority_name: str | None = None
    category_name: str | None = None
    requester_id: int | None = None
    requester_name: str | None = None
    assigned_to_id: int | None
    assigned_to_name: str | None = None
    assigned_team_id: int | None
    contact_phone: str | None
    contact_email: str | None
    resolution_note: str | None
    acknowledged_at: datetime | None
    assigned_at: datetime | None
    accepted_at: datetime | None
    resolved_at: datetime | None
    closed_at: datetime | None
    sla_due_at: datetime | None
    is_overdue: bool
    escalated: bool
    created_at: datetime
    updated_at: datetime | None = None


class PublicTicketCreatedOut(TicketOut):
    access_pin: str
    pin_message: str = "Save this PIN — you need it with your ticket number to track progress."


class TicketDetailOut(TicketOut):
    comments: list[TicketCommentOut] = []
    attachments: list[TicketAttachmentOut] = []
    status_history: list[TicketStatusHistoryOut] = []
    assignments: list[TicketAssignmentOut] = []


class TicketSearchParams(BaseModel):
    q: str | None = None
    ticket_number: str | None = None
    status: str | None = None
    priority: str | None = None
    category_id: int | None = None
    department_id: int | None = None
    assigned_to_id: int | None = None
    requester_id: int | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None
    overdue_only: bool = False
