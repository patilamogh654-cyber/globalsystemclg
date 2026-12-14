from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AgentApproval


def get_agent_approval_by_id(db: Session, approval_id: int) -> AgentApproval | None:
    """Fetch an AgentApproval by primary key."""
    return db.get(AgentApproval, approval_id)


def list_agent_approvals(
    db: Session, agent_name: str | None = None
) -> list[AgentApproval]:
    """List AgentApprovals ordered by newest first."""
    stmt = select(AgentApproval).order_by(AgentApproval.id.desc())
    if agent_name is not None:
        stmt = stmt.where(AgentApproval.agent_name == agent_name)
    return list(db.scalars(stmt).all())


def save_agent_approval(db: Session, approval: AgentApproval) -> AgentApproval:
    """Persist an AgentApproval record and refresh it."""
    db.add(approval)
    db.commit()
    db.refresh(approval)
    return approval
