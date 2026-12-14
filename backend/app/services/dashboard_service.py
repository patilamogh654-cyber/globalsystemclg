from sqlalchemy.orm import Session

from app.repositories.dashboard_repository import fetch_dashboard_counts
from app.schemas.dashboard import DashboardSummaryResponse


def get_dashboard_summary(db: Session) -> DashboardSummaryResponse:
    """Build the dashboard summary response from database counts."""
    (
        active_clients,
        active_projects,
        draft_requirements_count,
        unpaid_invoices_count,
    ) = fetch_dashboard_counts(db)
    return DashboardSummaryResponse(
        active_clients=active_clients,
        active_projects=active_projects,
        draft_requirements_count=draft_requirements_count,
        unpaid_invoices_count=unpaid_invoices_count,
    )
