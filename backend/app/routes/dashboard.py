from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import require_role
from app.schemas.dashboard import DashboardSummaryResponse
from app.services.dashboard_service import get_dashboard_summary

ALL_ROLES = ("Admin", "PM", "Developer", "Finance")

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get(
    "/summary",
    response_model=DashboardSummaryResponse,
    dependencies=[Depends(require_role(*ALL_ROLES))],
)
def read_dashboard_summary(
    db: Session = Depends(get_db),
) -> DashboardSummaryResponse:
    """Return aggregated dashboard counts (all authenticated roles)."""
    return get_dashboard_summary(db)
