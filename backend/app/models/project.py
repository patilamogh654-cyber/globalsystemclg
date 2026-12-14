from enum import Enum

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class ProjectStage(str, Enum):
    """Allowed sequential stages for a project."""

    REQUIREMENTS = "requirements"
    PLANNING = "planning"
    DEVELOPMENT = "development"
    TESTING = "testing"
    RELEASED = "released"


ALLOWED_STAGES_SQL = "stage IN ('requirements', 'planning', 'development', 'testing', 'released')"


class Project(Base):
    """Project tracked against a client system."""

    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint(ALLOWED_STAGES_SQL, name="ck_projects_stage"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_system_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(
            "client_systems.id",
            name="fk_projects_client_system_id_client_systems",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    stage: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=ProjectStage.REQUIREMENTS.value,
        server_default=ProjectStage.REQUIREMENTS.value,
    )

    client_system = relationship("ClientSystem")
