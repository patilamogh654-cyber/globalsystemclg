from calendar import monthrange
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Invoice, InvoiceStatus, Requirement, Subscription, UsageRecord
from app.repositories.employee_repository import get_employee_by_id

BILLING_READ_ROLES = ("Admin", "PM", "Developer", "Finance")
COLLECTIONS_TOOL_ROLES = ("Admin", "Finance")
REQUIREMENT_TOOL_ROLES = ("Admin", "PM", "Developer")


def _authorize(
    db: Session,
    employee_id: int,
    role: str | None,
    allowed_roles: tuple[str, ...],
) -> None:
    """Verify the employee exists, is active, matches role if given, and has permission."""
    employee = get_employee_by_id(db, employee_id)
    if employee is None or not employee.is_active:
        raise PermissionError("Employee not found or inactive.")

    actual_role = employee.role.name
    if role is not None and role != actual_role:
        raise PermissionError("Role mismatch for employee.")

    if actual_role not in allowed_roles:
        raise PermissionError(
            f"Role '{actual_role}' is not permitted to access this tool."
        )


def _parse_month_bounds(month: str) -> tuple[date, date]:
    """Parse 'YYYY-MM' into inclusive (start_date, end_date)."""
    try:
        year_str, month_str = month.split("-", 1)
        year = int(year_str)
        month_num = int(month_str)
        last_day = monthrange(year, month_num)[1]
    except (ValueError, TypeError) as exc:
        raise ValueError(f"Invalid month '{month}'; expected YYYY-MM.") from exc
    return date(year, month_num, 1), date(year, month_num, last_day)


def get_usage_by_month(
    db: Session,
    client_id: int,
    month: str,
    *,
    employee_id: int,
    role: str | None = None,
) -> dict[str, Any]:
    """Return monthly usage records and total quantity for a client."""
    _authorize(db, employee_id, role, BILLING_READ_ROLES)
    start_date, end_date = _parse_month_bounds(month)

    stmt = (
        select(UsageRecord)
        .join(Subscription, UsageRecord.subscription_id == Subscription.id)
        .where(
            Subscription.client_id == client_id,
            UsageRecord.recorded_date >= start_date,
            UsageRecord.recorded_date <= end_date,
        )
        .order_by(UsageRecord.recorded_date, UsageRecord.id)
    )
    records = list(db.scalars(stmt).all())
    total_quantity = sum(rec.quantity for rec in records)
    return {
        "client_id": client_id,
        "month": month,
        "total_quantity": total_quantity,
        "records": [
            {
                "id": rec.id,
                "subscription_id": rec.subscription_id,
                "quantity": rec.quantity,
                "recorded_date": rec.recorded_date.isoformat(),
            }
            for rec in records
        ],
    }


def get_invoices(
    db: Session,
    client_id: int,
    *,
    employee_id: int,
    role: str | None = None,
) -> list[dict[str, Any]]:
    """Return all invoices for a client."""
    _authorize(db, employee_id, role, BILLING_READ_ROLES)

    stmt = (
        select(Invoice)
        .where(Invoice.client_id == client_id)
        .order_by(Invoice.period_start, Invoice.id)
    )
    invoices = list(db.scalars(stmt).all())
    return [
        {
            "id": inv.id,
            "client_id": inv.client_id,
            "subscription_id": inv.subscription_id,
            "period_start": inv.period_start.isoformat(),
            "period_end": inv.period_end.isoformat(),
            "total_usage": inv.total_usage,
            "total_amount": float(inv.total_amount),
            "status": inv.status,
        }
        for inv in invoices
    ]


def compare_months(
    db: Session,
    client_id: int,
    month_a: str,
    month_b: str,
    *,
    employee_id: int,
    role: str | None = None,
) -> dict[str, Any]:
    """Compare monthly usage totals between two YYYY-MM months."""
    usage_a = get_usage_by_month(
        db, client_id, month_a, employee_id=employee_id, role=role
    )
    usage_b = get_usage_by_month(
        db, client_id, month_b, employee_id=employee_id, role=role
    )

    total_a = usage_a["total_quantity"]
    total_b = usage_b["total_quantity"]
    difference = total_b - total_a
    pct_change = round((difference / total_a) * 100, 2) if total_a > 0 else None
    return {
        "client_id": client_id,
        "month_a": month_a,
        "month_b": month_b,
        "total_a": total_a,
        "total_b": total_b,
        "difference": difference,
        "pct_change": pct_change,
    }


def get_requirements(
    db: Session,
    project_id: int,
    *,
    employee_id: int,
    role: str | None = None,
) -> list[dict[str, Any]]:
    """Return all requirements for a project (Admin/PM/Developer)."""
    _authorize(db, employee_id, role, REQUIREMENT_TOOL_ROLES)

    stmt = (
        select(Requirement)
        .where(Requirement.project_id == project_id)
        .order_by(Requirement.id)
    )
    requirements = list(db.scalars(stmt).all())
    return [
        {
            "id": req.id,
            "project_id": req.project_id,
            "title": req.title,
            "description": req.description,
            "status": req.status,
            "created_by": req.created_by,
        }
        for req in requirements
    ]


def get_overdue_invoices(
    db: Session,
    *,
    employee_id: int,
    role: str | None = None,
) -> list[dict[str, Any]]:
    """Return all overdue invoices (Admin/Finance)."""
    _authorize(db, employee_id, role, COLLECTIONS_TOOL_ROLES)

    stmt = (
        select(Invoice)
        .where(Invoice.status == InvoiceStatus.OVERDUE.value)
        .order_by(Invoice.period_start, Invoice.id)
    )
    invoices = list(db.scalars(stmt).all())
    return [
        {
            "id": inv.id,
            "client_id": inv.client_id,
            "subscription_id": inv.subscription_id,
            "period_start": inv.period_start.isoformat(),
            "period_end": inv.period_end.isoformat(),
            "total_usage": inv.total_usage,
            "total_amount": float(inv.total_amount),
            "status": inv.status,
        }
        for inv in invoices
    ]
