from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import require_role
from app.schemas.auth import CurrentEmployee
from app.schemas.billing import (
    InvoiceGenerateRequest,
    InvoiceResponse,
    SubscriptionCreate,
    SubscriptionResponse,
    SubscriptionUpdate,
    UsageRecordCreate,
    UsageRecordResponse,
    UsageRecordUpdate,
)
from app.services.audit_service import write_audit
from app.services.billing_service import (
    create_subscription_record,
    create_usage_record_entry,
    generate_invoice_record,
    list_all_invoices,
    list_all_subscriptions,
    list_all_usage_records,
    update_subscription_record,
    update_usage_record_entry,
)

ALL_ROLES = ("Admin", "PM", "Developer", "Finance")
FINANCE_ROLES = ("Finance", "Admin")

router = APIRouter(tags=["billing"])


@router.get(
    "/subscriptions",
    response_model=list[SubscriptionResponse],
    dependencies=[Depends(require_role(*ALL_ROLES))],
)
def get_subscriptions(db: Session = Depends(get_db)) -> list[SubscriptionResponse]:
    """List all subscriptions (all authenticated roles)."""
    return list_all_subscriptions(db)


@router.post(
    "/subscriptions",
    response_model=SubscriptionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_subscription(
    payload: SubscriptionCreate,
    current_employee: CurrentEmployee = Depends(require_role(*FINANCE_ROLES)),
    db: Session = Depends(get_db),
) -> SubscriptionResponse:
    """Create a subscription (Finance and Admin only)."""
    subscription = create_subscription_record(db, payload)
    write_audit(
        db,
        employee_id=current_employee.id,
        action="subscription_created",
        entity_type="subscription",
        entity_id=subscription.id,
    )
    return subscription


@router.patch("/subscriptions/{subscription_id}", response_model=SubscriptionResponse)
def patch_subscription(
    subscription_id: int,
    payload: SubscriptionUpdate,
    current_employee: CurrentEmployee = Depends(require_role(*FINANCE_ROLES)),
    db: Session = Depends(get_db),
) -> SubscriptionResponse:
    """Update a subscription (Finance and Admin only)."""
    subscription = update_subscription_record(db, subscription_id, payload)
    write_audit(
        db,
        employee_id=current_employee.id,
        action="subscription_updated",
        entity_type="subscription",
        entity_id=subscription.id,
    )
    return subscription


@router.get(
    "/usage-records",
    response_model=list[UsageRecordResponse],
    dependencies=[Depends(require_role(*ALL_ROLES))],
)
def get_usage_records(
    subscription_id: int | None = None,
    db: Session = Depends(get_db),
) -> list[UsageRecordResponse]:
    """List usage records (all authenticated roles)."""
    return list_all_usage_records(db, subscription_id=subscription_id)


@router.post(
    "/usage-records",
    response_model=UsageRecordResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_usage_record(
    payload: UsageRecordCreate,
    current_employee: CurrentEmployee = Depends(require_role(*FINANCE_ROLES)),
    db: Session = Depends(get_db),
) -> UsageRecordResponse:
    """Create a usage record (Finance and Admin only)."""
    record = create_usage_record_entry(db, payload)
    write_audit(
        db,
        employee_id=current_employee.id,
        action="usage_record_created",
        entity_type="usage_record",
        entity_id=record.id,
    )
    return record


@router.patch("/usage-records/{record_id}", response_model=UsageRecordResponse)
def patch_usage_record(
    record_id: int,
    payload: UsageRecordUpdate,
    current_employee: CurrentEmployee = Depends(require_role(*FINANCE_ROLES)),
    db: Session = Depends(get_db),
) -> UsageRecordResponse:
    """Update a usage record (Finance and Admin only)."""
    record = update_usage_record_entry(db, record_id, payload)
    write_audit(
        db,
        employee_id=current_employee.id,
        action="usage_record_updated",
        entity_type="usage_record",
        entity_id=record.id,
    )
    return record


@router.get(
    "/invoices",
    response_model=list[InvoiceResponse],
    dependencies=[Depends(require_role(*ALL_ROLES))],
)
def get_invoices(db: Session = Depends(get_db)) -> list[InvoiceResponse]:
    """List all invoices (all authenticated roles)."""
    return list_all_invoices(db)


@router.post(
    "/invoices/generate",
    response_model=InvoiceResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_invoice(
    payload: InvoiceGenerateRequest,
    current_employee: CurrentEmployee = Depends(require_role(*FINANCE_ROLES)),
    db: Session = Depends(get_db),
) -> InvoiceResponse:
    """Generate a draft invoice for a subscription period (Finance and Admin only)."""
    invoice = generate_invoice_record(db, payload)
    write_audit(
        db,
        employee_id=current_employee.id,
        action="invoice_generated",
        entity_type="invoice",
        entity_id=invoice.id,
    )
    return invoice
