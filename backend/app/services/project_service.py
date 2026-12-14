from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Project, ProjectStage
from app.repositories.project_repository import (
    get_client_system,
    get_project_by_id,
    list_projects,
    save_project,
)
from app.schemas.project import ProjectCreate

STAGE_ORDER: tuple[ProjectStage, ...] = (
    ProjectStage.REQUIREMENTS,
    ProjectStage.PLANNING,
    ProjectStage.DEVELOPMENT,
    ProjectStage.TESTING,
    ProjectStage.RELEASED,
)

NEXT_STAGE: dict[ProjectStage, ProjectStage | None] = {
    STAGE_ORDER[i]: (STAGE_ORDER[i + 1] if i + 1 < len(STAGE_ORDER) else None)
    for i in range(len(STAGE_ORDER))
}


def create_project_record(db: Session, payload: ProjectCreate) -> Project:
    """Create a project linked to an existing client system."""
    if get_client_system(db, payload.client_system_id) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid client_system_id",
        )
    project = Project(
        client_system_id=payload.client_system_id,
        name=payload.name,
        stage=payload.stage.value,
    )
    return save_project(db, project)


def list_all_projects(db: Session) -> list[Project]:
    """List all projects."""
    return list_projects(db)


def advance_project_stage(
    db: Session, project_id: int, target_stage: ProjectStage
) -> Project:
    """Move a project strictly to the immediately next stage."""
    project = get_project_by_id(db, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    current_stage = ProjectStage(project.stage)
    allowed_next = NEXT_STAGE[current_stage]

    if allowed_next is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Project is already in final stage '{current_stage.value}' and cannot transition further.",
        )

    if target_stage != allowed_next:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid stage transition from '{current_stage.value}' to '{target_stage.value}'. "
                f"Only '{allowed_next.value}' is allowed next."
            ),
        )

    project.stage = target_stage.value
    return save_project(db, project)
