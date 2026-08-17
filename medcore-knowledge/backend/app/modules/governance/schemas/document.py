from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class DocumentCreate(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    subtitle: str | None = None
    description: str | None = None
    document_type_code: str
    department_id: int
    owner_user_id: int | None = None
    classification_code: str = "internal"
    visibility_scope: str = "hospital"
    review_period_months: int | None = None
    keywords: str | None = None
    tags: str | None = None
    markdown_body: str | None = None


class VersionCreate(BaseModel):
    bump: str = Field(default="minor", pattern="^(major|minor)$")
    change_description: str | None = None
    markdown_body: str | None = None


class MarkdownBody(BaseModel):
    body: str
    change_description: str | None = None


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    version_label: str
    version_major: int
    version_minor: int
    lifecycle_state: str
    content_source: str
    change_description: str | None
    effective_date: date | None
    next_review_date: date | None
    processing_status: str
    processing_error: str | None = None
    created_at: datetime | None = None


class DocumentListOut(BaseModel):
    document_ref: str
    title: str
    document_type: str
    department: str
    classification: str
    lifecycle_state: str
    version: str | None
    effective_date: date | None
    next_review_date: date | None
    owner_name: str | None = None


class DocumentDetailOut(BaseModel):
    document_ref: str
    title: str
    subtitle: str | None
    description: str | None
    document_type: str
    department: str
    department_code: str
    facility_prefix: str
    classification: str
    visibility_scope: str = "hospital"
    lifecycle_state: str
    owner_name: str | None
    author_name: str | None
    review_period_months: int | None
    next_review_date: date | None
    keywords: str | None
    tags: str | None
    current_version: VersionOut | None
    latest_version: VersionOut | None
    markdown_body: str | None = None
    sample_disclaimer: bool = False
    workflow: dict | None = None
    has_file: bool = False
    original_filename: str | None = None
    mime_type: str | None = None
