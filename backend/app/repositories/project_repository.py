from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ClientSystem, Project


def get_project_by_id(db: Session, project_id: int) -> Project | None:
    """Fetch a project by primary key."""
    return db.get(Project, project_id)


def list_projects(db: Session) -> list[Project]:
    """Return all projects ordered by id."""
    return list(db.scalars(select(Project).order_by(Project.id)).all())


def get_client_system(db: Session, client_system_id: int) -> ClientSystem | None:
    """Fetch a client system by primary key."""
    return db.get(ClientSystem, client_system_id)


def save_project(db: Session, project: Project) -> Project:
    """Persist a project record and refresh it."""
    db.add(project)
    db.commit()
    db.refresh(project)
    return project
