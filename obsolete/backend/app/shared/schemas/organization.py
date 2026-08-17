from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DepartmentCreate(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None
    is_active: bool = True


class DepartmentUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    is_active: bool | None = None


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    description: str | None
    is_active: bool


class LocationCreate(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=150)
    department_id: int | None = None
    description: str | None = None
    is_active: bool = True


class LocationUpdate(BaseModel):
    name: str | None = None
    department_id: int | None = None
    description: str | None = None
    is_active: bool | None = None


class LocationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    department_id: int | None
    description: str | None
    is_active: bool


class SupportTeamCreate(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None
    department_id: int | None = None
    member_ids: list[int] = Field(default_factory=list)
    is_active: bool = True


class SupportTeamUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    department_id: int | None = None
    member_ids: list[int] | None = None
    is_active: bool | None = None


class SupportTeamOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    description: str | None
    department_id: int | None
    is_active: bool
    member_ids: list[int] = []


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    message: str
    event_type: str
    ticket_id: int | None
    is_read: bool
    channel: str
    created_at: datetime


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int | None
    action: str
    entity_type: str
    entity_id: str | None
    ticket_id: int | None
    details: str | None
    ip_address: str | None
    created_at: datetime
