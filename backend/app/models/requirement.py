from enum import Enum

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class RequirementStatus(str, Enum):
    """Allowed statuses for a requirement."""

    DRAFT = "draft"
    APPROVED = "approved"
    REJECTED = "rejected"


ALLOWED_REQUIREMENT_STATUSES_SQL = "status IN ('draft', 'approved', 'rejected')"


class Requirement(Base):
    """Project requirement authored by an employee."""

    __tablename__ = "requirements"
    __table_args__ = (
        CheckConstraint(ALLOWED_REQUIREMENT_STATUSES_SQL, name="ck_requirements_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(
            "projects.id",
            name="fk_requirements_project_id_projects",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=RequirementStatus.DRAFT.value,
        server_default=RequirementStatus.DRAFT.value,
    )
    created_by: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(
            "employees.id",
            name="fk_requirements_created_by_employees",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    project = relationship("Project")
    author = relationship("Employee")
