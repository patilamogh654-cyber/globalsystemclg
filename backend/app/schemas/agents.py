from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from app.models.agent_approval import AgentApprovalStatus


class BillingAnalystAskRequest(BaseModel):
    """Question payload for the Billing Analyst agent."""

    question: str


class BillingAnalystAskResponse(BaseModel):
    """Response from the Billing Analyst agent."""

    answer: str
    loops: int
    tools_called: list[str]


class RequirementsProposeRequest(BaseModel):
    """Payload to propose a structured requirement via the Requirements Agent."""

    project_id: int
    prompt: str


class ApprovalDecisionRequest(BaseModel):
    """Human decision for a pending AgentApproval."""

    decision: Literal["approved", "rejected"]


class AgentApprovalResponse(BaseModel):
    """Persisted AgentApproval response schema."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    agent_name: str
    proposed_data: dict[str, Any]
    status: AgentApprovalStatus
    created_at: datetime
    decided_by: int | None
    decided_at: datetime | None
    created_requirement_id: int | None = None
    audit_log_id: int | None = None
