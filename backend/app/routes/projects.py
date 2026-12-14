from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import require_role
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectStageUpdate
from app.services.project_service import (
    advance_project_stage,
    create_project_record,
    list_all_projects,
)

ALL_ROLES = ("Admin", "PM", "Developer", "Finance")
WRITE_ROLES = ("Admin", "PM")

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get(
    "",
    response_model=list[ProjectResponse],
    dependencies=[Depends(require_role(*ALL_ROLES))],
)
def get_projects(db: Session = Depends(get_db)) -> list[ProjectResponse]:
    """List all projects (all authenticated roles)."""
    return list_all_projects(db)


@router.post(
    "",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_role(*WRITE_ROLES))],
)
def create_project(
    payload: ProjectCreate,
    db: Session = Depends(get_db),
) -> ProjectResponse:
    """Create a project (Admin and PM only)."""
    return create_project_record(db, payload)


@router.patch(
    "/{project_id}/stage",
    response_model=ProjectResponse,
    dependencies=[Depends(require_role(*WRITE_ROLES))],
)
def patch_project_stage(
    project_id: int,
    payload: ProjectStageUpdate,
    db: Session = Depends(get_db),
) -> ProjectResponse:
    """Advance a project to the immediately next stage (Admin and PM only)."""
    return advance_project_stage(db, project_id, payload.stage)
