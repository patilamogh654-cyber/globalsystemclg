from pydantic import BaseModel


class DashboardSummaryResponse(BaseModel):
    """Aggregated counts for the main dashboard."""

    active_clients: int
    active_projects: int
    draft_requirements_count: int
    unpaid_invoices_count: int
