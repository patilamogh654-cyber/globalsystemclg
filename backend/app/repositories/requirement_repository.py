from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Project, Requirement


def get_requirement_by_id(db: Session, requirement_id: int) -> Requirement | None:
    """Fetch a requirement by primary key."""
    return db.get(Requirement, requirement_id)


def list_requirements(db: Session, project_id: int | None = None) -> list[Requirement]:
    """Return requirements ordered by id, optionally filtered by project_id."""
    stmt = select(Requirement).order_by(Requirement.id)
    if project_id is not None:
        stmt = stmt.where(Requirement.project_id == project_id)
    return list(db.scalars(stmt).all())


def get_project(db: Session, project_id: int) -> Project | None:
    """Fetch a project by primary key."""
    return db.get(Project, project_id)


def save_requirement(db: Session, requirement: Requirement) -> Requirement:
    """Persist a requirement record and refresh it."""
    db.add(requirement)
    db.commit()
    db.refresh(requirement)
    return requirement
