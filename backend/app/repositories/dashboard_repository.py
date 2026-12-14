from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Client, Invoice, InvoiceStatus, Project, ProjectStage, Requirement, RequirementStatus


def fetch_dashboard_counts(db: Session) -> tuple[int, int, int, int]:
    """Return (active_clients, active_projects, draft_requirements_count, unpaid_invoices_count)."""
    active_clients = db.scalar(
        select(func.count(Client.id)).where(Client.status == "active")
    ) or 0
    active_projects = db.scalar(
        select(func.count(Project.id)).where(Project.stage != ProjectStage.RELEASED.value)
    ) or 0
    draft_requirements_count = db.scalar(
        select(func.count(Requirement.id)).where(
            Requirement.status == RequirementStatus.DRAFT.value
        )
    ) or 0
    unpaid_invoices_count = db.scalar(
        select(func.count(Invoice.id)).where(
            Invoice.status.in_([InvoiceStatus.SENT.value, InvoiceStatus.OVERDUE.value])
        )
    ) or 0
    return (
        int(active_clients),
        int(active_projects),
        int(draft_requirements_count),
        int(unpaid_invoices_count),
    )
