from datetime import datetime
from enum import Enum
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class AgentApprovalStatus(str, Enum):
    """Allowed statuses for a pending agent proposal."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


ALLOWED_APPROVAL_STATUSES_SQL = "status IN ('pending', 'approved', 'rejected')"


class AgentApproval(Base):
    """Persisted human-in-the-loop approval record for agent proposals."""

    __tablename__ = "agent_approvals"
    __table_args__ = (
        CheckConstraint(
            ALLOWED_APPROVAL_STATUSES_SQL,
            name="ck_agent_approvals_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    agent_name: Mapped[str] = mapped_column(String(100), nullable=False)
    proposed_data: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=AgentApprovalStatus.PENDING.value,
        server_default=AgentApprovalStatus.PENDING.value,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    decided_by: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey(
            "employees.id",
            name="fk_agent_approvals_decided_by_employees",
            ondelete="RESTRICT",
        ),
        nullable=True,
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    decider = relationship("Employee")
