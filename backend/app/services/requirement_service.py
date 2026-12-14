from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Requirement, RequirementStatus
from app.repositories.requirement_repository import (
    get_project,
    get_requirement_by_id,
    list_requirements,
    save_requirement,
)
from app.schemas.requirement import RequirementCreate


def create_requirement_record(
    db: Session, payload: RequirementCreate, created_by: int
) -> Requirement:
    """Create a requirement in draft status for an existing project."""
    if get_project(db, payload.project_id) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid project_id",
        )

    requirement = Requirement(
        project_id=payload.project_id,
        title=payload.title,
        description=payload.description,
        status=RequirementStatus.DRAFT.value,
        created_by=created_by,
    )
    return save_requirement(db, requirement)


def list_all_requirements(
    db: Session, project_id: int | None = None
) -> list[Requirement]:
    """List requirements."""
    return list_requirements(db, project_id=project_id)


def update_requirement_status(
    db: Session, requirement_id: int, new_status: str
) -> Requirement:
    """Approve or reject an existing requirement."""
    requirement = get_requirement_by_id(db, requirement_id)
    if requirement is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requirement not found",
        )

    requirement.status = new_status
    return save_requirement(db, requirement)
