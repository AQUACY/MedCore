from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class LoginRequest(BaseModel):
    username: str
    password: str


class RoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str


class DepartmentBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str


class FacilityBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    document_prefix: str


class UserBase(BaseModel):
    email: str
    username: str = Field(min_length=3, max_length=100)
    full_name: str = Field(min_length=1, max_length=200)
    phone: str | None = None
    department_id: int | None = None
    facility_id: int | None = None

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("Invalid email")
        return v.lower()


class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)
    role_codes: list[str] = Field(default_factory=lambda: ["reader"])
    is_active: bool = True


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    phone: str | None = None
    current_password: str | None = None
    new_password: str | None = Field(default=None, min_length=8, max_length=128)


class UserUpdate(BaseModel):
    email: str | None = None
    full_name: str | None = None
    phone: str | None = None
    department_id: int | None = None
    facility_id: int | None = None
    role_codes: list[str] | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    username: str
    full_name: str
    phone: str | None
    department_id: int | None
    facility_id: int | None
    is_active: bool
    auth_provider: str
    roles: list[RoleOut] = []
    created_at: datetime | None = None


class MeOut(UserOut):
    permissions: list[str] = []
    department: DepartmentBrief | None = None
    facility: FacilityBrief | None = None
