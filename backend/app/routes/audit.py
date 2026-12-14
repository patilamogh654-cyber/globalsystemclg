from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import require_role
from app.models import AuditLog
from app.schemas.audit import AuditLogResponse

ALL_ROLES = ("Admin", "PM", "Developer", "Finance")

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get(
    "",
    response_model=list[AuditLogResponse],
    dependencies=[Depends(require_role(*ALL_ROLES))],
)
def get_audit_logs(db: Session = Depends(get_db)) -> list[AuditLogResponse]:
    """Return recent audit log entries (newest first)."""
    logs = list(db.scalars(select(AuditLog).order_by(AuditLog.id.desc())).all())
    return [AuditLogResponse.model_validate(entry) for entry in logs]
