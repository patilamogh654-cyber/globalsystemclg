from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import require_role
from app.schemas.auth import CurrentEmployee
from app.schemas.project import ProjectCreate, ProjectResponse, ProjectStageUpdate
from app.services.audit_service import write_audit
from app.services.project_service import (
    advance_project_stage,
    create_project_record,
    list_all_projects,
)

READ_ROLES = ("Admin", "PM", "Developer")
CREATE_ROLES = ("Admin",)
STAGE_ROLES = ("Admin", "PM")

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get(
    "",
    response_model=list[ProjectResponse],
    dependencies=[Depends(require_role(*READ_ROLES))],
)
def get_projects(db: Session = Depends(get_db)) -> list[ProjectResponse]:
    """List projects (Admin, PM, and Developer)."""
    return list_all_projects(db)


@router.post(
    "",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_project(
    payload: ProjectCreate,
    current_employee: CurrentEmployee = Depends(require_role(*CREATE_ROLES)),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    """Create a project (Admin only)."""
    project = create_project_record(db, payload)
    write_audit(
        db,
        employee_id=current_employee.id,
        action="project_created",
        entity_type="project",
        entity_id=project.id,
    )
    return project


@router.patch("/{project_id}/stage", response_model=ProjectResponse)
def patch_project_stage(
    project_id: int,
    payload: ProjectStageUpdate,
    current_employee: CurrentEmployee = Depends(require_role(*STAGE_ROLES)),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    """Advance a project to the immediately next stage (Admin and PM only)."""
    project = advance_project_stage(db, project_id, payload.stage)
    write_audit(
        db,
        employee_id=current_employee.id,
        action="project_stage_updated",
        entity_type="project",
        entity_id=project.id,
        details={"stage": project.stage},
    )
    return project
