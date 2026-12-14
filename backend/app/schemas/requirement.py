from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.models.requirement import RequirementStatus


class RequirementCreate(BaseModel):
    """Payload to create a draft requirement."""

    project_id: int
    title: str
    description: str = ""


class RequirementStatusUpdate(BaseModel):
    """Payload to approve or reject a requirement."""

    status: Literal["approved", "rejected"]


class RequirementResponse(BaseModel):
    """Public requirement response schema."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    title: str
    description: str
    status: RequirementStatus
    created_by: int
