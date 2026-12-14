from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import require_role
from app.schemas.auth import CurrentEmployee
from app.schemas.requirement import (
    RequirementCreate,
    RequirementResponse,
    RequirementStatusUpdate,
)
from app.services.audit_service import write_audit
from app.services.requirement_service import (
    create_requirement_record,
    list_all_requirements,
    update_requirement_status,
)

ALL_ROLES = ("Admin", "PM", "Developer", "Finance")
CREATE_ROLES = ("Developer", "PM", "Admin")
APPROVE_ROLES = ("Admin", "PM")

router = APIRouter(prefix="/requirements", tags=["requirements"])


@router.get(
    "",
    response_model=list[RequirementResponse],
    dependencies=[Depends(require_role(*ALL_ROLES))],
)
def get_requirements(
    project_id: int | None = None,
    db: Session = Depends(get_db),
) -> list[RequirementResponse]:
    """List requirements (all authenticated roles)."""
    return list_all_requirements(db, project_id=project_id)


@router.post(
    "",
    response_model=RequirementResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_requirement(
    payload: RequirementCreate,
    current_employee: CurrentEmployee = Depends(require_role(*CREATE_ROLES)),
    db: Session = Depends(get_db),
) -> RequirementResponse:
    """Create a requirement in draft status (Developer, PM, Admin)."""
    requirement = create_requirement_record(db, payload, created_by=current_employee.id)
    write_audit(
        db,
        employee_id=current_employee.id,
        action="requirement_created",
        entity_type="requirement",
        entity_id=requirement.id,
    )
    return requirement


@router.patch("/{requirement_id}/status", response_model=RequirementResponse)
def patch_requirement_status(
    requirement_id: int,
    payload: RequirementStatusUpdate,
    current_employee: CurrentEmployee = Depends(require_role(*APPROVE_ROLES)),
    db: Session = Depends(get_db),
) -> RequirementResponse:
    """Approve or reject a requirement (Admin and PM only)."""
    requirement = update_requirement_status(db, requirement_id, payload.status)
    write_audit(
        db,
        employee_id=current_employee.id,
        action="requirement_status_updated",
        entity_type="requirement",
        entity_id=requirement.id,
        details={"status": requirement.status},
    )
    return requirement
