from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class CommentBody(BaseModel):
    comment: str | None = None
    change_description: str | None = None


class PublishBody(BaseModel):
    effective_date: date | None = None


class EvidenceOut(BaseModel):
    actor_name: str | None = None
    actor_role: str | None = None
    action: str
    comment: str | None = None
    version_label: str
    occurred_at: datetime | None = None


class StageOut(BaseModel):
    id: int
    name: str
    position: int
    status: str
    assigned_to: str | None = None
    can_act: bool = False


class WorkflowOut(BaseModel):
    definition: str
    status: str
    stages: list[StageOut] = []
    evidence: list[EvidenceOut] = []


class InboxItemOut(BaseModel):
    stage_id: int
    stage_name: str
    document_ref: str
    title: str
    version_label: str
    department: str
    submitted: datetime | None = None


class WorkItemOut(BaseModel):
    document_ref: str
    title: str
    version_label: str | None = None
    lifecycle_state: str
    department: str
    document_type: str


class MyWorkOut(BaseModel):
    drafts: list[WorkItemOut]
    in_review: list[WorkItemOut]
    ready_to_publish: list[WorkItemOut]
    inbox: list[InboxItemOut]


class ReviewDashOut(BaseModel):
    due_in_90: int
    due_in_30: int
    due_now: int
    overdue: int
    items: list[dict] = Field(default_factory=list)
