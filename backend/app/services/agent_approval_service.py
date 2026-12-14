from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import AgentApproval, AgentApprovalStatus, AuditLog
from app.repositories.agent_approval_repository import (
    get_agent_approval_by_id,
    list_agent_approvals,
    save_agent_approval,
)
from app.repositories.requirement_repository import get_project
from app.schemas.agents import AgentApprovalResponse
from app.schemas.requirement import RequirementCreate
from app.services.audit_service import write_audit
from app.services.collections_agent import run_collections_review
from app.services.requirement_service import create_requirement_record
from app.services.requirements_agent import run_requirements_propose


def propose_requirement_with_agent(
    db: Session,
    project_id: int,
    prompt: str,
    *,
    employee_id: int,
    role: str,
    llm: Any | None = None,
) -> AgentApproval:
    """Run Requirements Agent up to interrupt() and store a pending AgentApproval."""
    if get_project(db, project_id) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid project_id",
        )

    proposed_data = run_requirements_propose(
        db,
        project_id,
        prompt,
        employee_id=employee_id,
        role=role,
        llm=llm,
    )
    approval = AgentApproval(
        agent_name="requirements_agent",
        proposed_data=proposed_data,
        status=AgentApprovalStatus.PENDING.value,
    )
    return save_agent_approval(db, approval)


def list_requirement_approvals(db: Session) -> list[AgentApproval]:
    """List all requirements_agent approval records."""
    return list_agent_approvals(db, agent_name="requirements_agent")


def decide_requirement_approval(
    db: Session,
    approval_id: int,
    decision: str,
    *,
    decided_by: int,
) -> AgentApprovalResponse:
    """Approve (creating Requirement via normal service) or reject an AgentApproval."""
    approval = get_agent_approval_by_id(db, approval_id)
    if approval is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="AgentApproval not found",
        )
    if approval.status != AgentApprovalStatus.PENDING.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Approval already decided with status '{approval.status}'",
        )

    created_requirement_id: int | None = None
    if decision == AgentApprovalStatus.APPROVED.value:
        data = approval.proposed_data
        req = create_requirement_record(
            db,
            RequirementCreate(
                project_id=int(data["project_id"]),
                title=str(data["title"]),
                description=str(data.get("description", "")),
            ),
            created_by=decided_by,
        )
        created_requirement_id = req.id

    approval.status = decision
    approval.decided_by = decided_by
    approval.decided_at = datetime.now(timezone.utc)
    saved = save_agent_approval(db, approval)

    write_audit(
        db,
        employee_id=decided_by,
        action=f"requirement_approval_{decision}",
        entity_type="agent_approval",
        entity_id=saved.id,
        details={"created_requirement_id": created_requirement_id},
    )

    response = AgentApprovalResponse.model_validate(saved)
    response.created_requirement_id = created_requirement_id
    return response


def review_collections_with_agent(
    db: Session,
    *,
    employee_id: int,
    role: str,
    llm: Any | None = None,
) -> list[AgentApproval]:
    """Run Collections Agent up to interrupt() and store one pending approval per overdue invoice."""
    proposals = run_collections_review(
        db,
        employee_id=employee_id,
        role=role,
        llm=llm,
    )
    approvals: list[AgentApproval] = []
    for proposal in proposals:
        approval = AgentApproval(
            agent_name="collections_agent",
            proposed_data=proposal,
            status=AgentApprovalStatus.PENDING.value,
        )
        approvals.append(save_agent_approval(db, approval))
    return approvals


def record_collection_reminder_action(
    db: Session,
    approval: AgentApproval,
    *,
    actor_id: int,
) -> AuditLog:
    """Non-AI service function that records an approved collection reminder in audit_logs."""
    data = approval.proposed_data
    return write_audit(
        db,
        employee_id=actor_id,
        action="collection_reminder_approved",
        entity_type="invoice",
        entity_id=int(data["invoice_id"]),
        details={
            "approval_id": approval.id,
            "client_id": int(data["client_id"]),
            "total_amount": data.get("total_amount"),
            "reminder_text": data.get("reminder_text"),
        },
    )


def decide_collections_approval(
    db: Session,
    approval_id: int,
    decision: str,
    *,
    decided_by: int,
) -> AgentApprovalResponse:
    """Approve (writing an audit_log row via normal service) or reject a collections proposal."""
    approval = get_agent_approval_by_id(db, approval_id)
    if approval is None or approval.agent_name != "collections_agent":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Collections AgentApproval not found",
        )
    if approval.status != AgentApprovalStatus.PENDING.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Approval already decided with status '{approval.status}'",
        )

    audit_log_id: int | None = None
    if decision == AgentApprovalStatus.APPROVED.value:
        audit_entry = record_collection_reminder_action(
            db, approval, actor_id=decided_by
        )
        audit_log_id = audit_entry.id
    else:
        write_audit(
            db,
            employee_id=decided_by,
            action="collection_reminder_rejected",
            entity_type="agent_approval",
            entity_id=approval.id,
        )

    approval.status = decision
    approval.decided_by = decided_by
    approval.decided_at = datetime.now(timezone.utc)
    saved = save_agent_approval(db, approval)

    response = AgentApprovalResponse.model_validate(saved)
    response.audit_log_id = audit_log_id
    return response
