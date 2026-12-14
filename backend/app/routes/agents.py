from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import require_role
from app.schemas.agents import (
    AgentApprovalResponse,
    ApprovalDecisionRequest,
    BillingAnalystAskRequest,
    BillingAnalystAskResponse,
    RequirementsProposeRequest,
)
from app.schemas.auth import CurrentEmployee
from app.services.agent_approval_service import (
    decide_collections_approval,
    decide_requirement_approval,
    list_requirement_approvals,
    propose_requirement_with_agent,
    review_collections_with_agent,
)
from app.services.billing_analyst import run_billing_analyst

ALL_ROLES = ("Admin", "PM", "Developer", "Finance")
PROPOSE_ROLES = ("Developer", "PM", "Admin")
DECIDE_ROLES = ("PM", "Admin")
FINANCE_ROLES = ("Finance", "Admin")
APPROVAL_READ_ROLES = ("Admin", "PM", "Developer")

router = APIRouter(prefix="/agents", tags=["agents"])


@router.post("/billing-analyst/ask", response_model=BillingAnalystAskResponse)
def ask_billing_analyst(
    payload: BillingAnalystAskRequest,
    current_employee: CurrentEmployee = Depends(require_role(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> BillingAnalystAskResponse:
    """Ask the read-only Billing Analyst agent a question (all authenticated roles)."""
    result = run_billing_analyst(
        db,
        payload.question,
        employee_id=current_employee.id,
        role=current_employee.role,
    )
    return BillingAnalystAskResponse(
        answer=result["answer"],
        loops=result["loops"],
        tools_called=result["tools_called"],
    )


@router.post(
    "/requirements/propose",
    response_model=AgentApprovalResponse,
    status_code=status.HTTP_201_CREATED,
)
def propose_requirement(
    payload: RequirementsProposeRequest,
    current_employee: CurrentEmployee = Depends(require_role(*PROPOSE_ROLES)),
    db: Session = Depends(get_db),
) -> AgentApprovalResponse:
    """Run Requirements Agent up to interrupt() and store a pending AgentApproval."""
    approval = propose_requirement_with_agent(
        db,
        payload.project_id,
        payload.prompt,
        employee_id=current_employee.id,
        role=current_employee.role,
    )
    return AgentApprovalResponse.model_validate(approval)


@router.get(
    "/requirements/approvals",
    response_model=list[AgentApprovalResponse],
    dependencies=[Depends(require_role(*APPROVAL_READ_ROLES))],
)
def get_requirement_approvals(
    db: Session = Depends(get_db),
) -> list[AgentApprovalResponse]:
    """List requirements agent approval records."""
    return [AgentApprovalResponse.model_validate(a) for a in list_requirement_approvals(db)]


@router.post(
    "/requirements/approvals/{approval_id}/decide",
    response_model=AgentApprovalResponse,
)
def decide_requirement(
    approval_id: int,
    payload: ApprovalDecisionRequest,
    current_employee: CurrentEmployee = Depends(require_role(*DECIDE_ROLES)),
    db: Session = Depends(get_db),
) -> AgentApprovalResponse:
    """Approve or reject a pending requirement proposal (PM and Admin only)."""
    return decide_requirement_approval(
        db,
        approval_id,
        payload.decision,
        decided_by=current_employee.id,
    )


@router.post(
    "/collections/review",
    response_model=list[AgentApprovalResponse],
    status_code=status.HTTP_201_CREATED,
)
def review_collections(
    current_employee: CurrentEmployee = Depends(require_role(*FINANCE_ROLES)),
    db: Session = Depends(get_db),
) -> list[AgentApprovalResponse]:
    """Run Collections Agent up to interrupt() and store pending approvals (Finance/Admin)."""
    approvals = review_collections_with_agent(
        db,
        employee_id=current_employee.id,
        role=current_employee.role,
    )
    return [AgentApprovalResponse.model_validate(a) for a in approvals]


@router.post(
    "/collections/approvals/{approval_id}/decide",
    response_model=AgentApprovalResponse,
)
def decide_collections(
    approval_id: int,
    payload: ApprovalDecisionRequest,
    current_employee: CurrentEmployee = Depends(require_role(*FINANCE_ROLES)),
    db: Session = Depends(get_db),
) -> AgentApprovalResponse:
    """Approve or reject a collections reminder proposal (Finance/Admin)."""
    return decide_collections_approval(
        db,
        approval_id,
        payload.decision,
        decided_by=current_employee.id,
    )
