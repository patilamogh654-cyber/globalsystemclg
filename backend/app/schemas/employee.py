from datetime import datetime

from pydantic import BaseModel, ConfigDict


class EmployeeCreate(BaseModel):
    """Payload to create a new employee."""

    name: str
    email: str
    password: str
    role_id: int
    is_active: bool = True


class EmployeeUpdate(BaseModel):
    """Payload to partially update an employee."""

    name: str | None = None
    email: str | None = None
    password: str | None = None
    role_id: int | None = None
    is_active: bool | None = None


class EmployeeResponse(BaseModel):
    """Public employee representation without password_hash."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role_id: int
    is_active: bool
    created_at: datetime
