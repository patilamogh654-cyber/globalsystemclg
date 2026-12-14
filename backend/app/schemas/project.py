from pydantic import BaseModel, ConfigDict

from app.models.project import ProjectStage


class ProjectCreate(BaseModel):
    """Payload to create a project."""

    client_system_id: int
    name: str
    stage: ProjectStage = ProjectStage.REQUIREMENTS


class ProjectStageUpdate(BaseModel):
    """Payload to advance a project to its next stage."""

    stage: ProjectStage


class ProjectResponse(BaseModel):
    """Public project response schema."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    client_system_id: int
    name: str
    stage: ProjectStage
