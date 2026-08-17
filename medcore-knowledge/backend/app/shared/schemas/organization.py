from pydantic import BaseModel, ConfigDict, Field


class FacilityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    document_prefix: str
    is_active: bool


class FacilityUpdate(BaseModel):
    name: str | None = None
    document_prefix: str | None = Field(default=None, min_length=1, max_length=20)
    is_active: bool | None = None


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    facility_id: int
    code: str
    name: str
    description: str | None
    head_user_id: int | None
    approver_user_id: int | None
    is_active: bool


class DepartmentCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    code: str | None = Field(default=None, max_length=20)
    description: str | None = None
    head_user_id: int | None = None
    approver_user_id: int | None = None


class DepartmentUpdate(BaseModel):
    name: str | None = None
    code: str | None = None
    description: str | None = None
    head_user_id: int | None = None
    approver_user_id: int | None = None
    is_active: bool | None = None


class UnitOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    facility_id: int
    department_id: int | None = None
    department_name: str | None = None
    code: str
    name: str
    is_active: bool = True


class UnitCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    code: str | None = Field(default=None, max_length=50)
    department_id: int | None = None


class UnitUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    code: str | None = Field(default=None, max_length=50)
    department_id: int | None = None
    is_active: bool | None = None
