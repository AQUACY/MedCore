from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class EventCreate(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    kind: str = "clinical_meeting"
    scheduled_on: date | None = None
    venue: str | None = None
    description: str | None = None
    chair_name: str | None = None
    unit_ids: list[int] = Field(default_factory=list)


class EventUpdate(BaseModel):
    title: str | None = None
    kind: str | None = None
    scheduled_on: date | None = None
    venue: str | None = None
    description: str | None = None
    chair_name: str | None = None
    status: str | None = None
    unit_ids: list[int] | None = None
    attendee_count: int | None = None


class AttendeeIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    unit_id: int | None = None
    designation: str | None = None
    present: bool = True


class UnitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name: str
    department_id: int | None = None


class AssetOut(BaseModel):
    id: int
    kind: str
    title: str
    notes: str | None = None
    unit_id: int | None = None
    unit_name: str | None = None
    original_filename: str | None = None
    mime_type: str | None = None
    has_file: bool = False
    submitted_by: str | None = None
    submitted_at: datetime | None = None


class AttendeeOut(BaseModel):
    id: int
    full_name: str
    unit_id: int | None = None
    unit_name: str | None = None
    designation: str | None = None
    present: bool = True


class EventListOut(BaseModel):
    id: int
    title: str
    kind: str
    scheduled_on: date | None = None
    venue: str | None = None
    status: str
    chair_name: str | None = None
    presentation_count: int = 0
    attendee_count: int = 0
    unit_count: int = 0


class EventDetailOut(EventListOut):
    description: str | None = None
    briefing_markdown: str | None = None
    units: list[UnitOut] = Field(default_factory=list)
    assets: list[AssetOut] = Field(default_factory=list)
    attendance: list[AttendeeOut] = Field(default_factory=list)
