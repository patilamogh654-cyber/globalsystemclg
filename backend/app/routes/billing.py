from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import require_role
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
    dependencies=[Depends(require_role(*FINANCE_ROLES))],
)
def create_subscription(
    payload: SubscriptionCreate,
    db: Session = Depends(get_db),
) -> SubscriptionResponse:
    """Create a subscription (Finance and Admin only)."""
    return create_subscription_record(db, payload)


@router.patch(
    "/subscriptions/{subscription_id}",
    response_model=SubscriptionResponse,
    dependencies=[Depends(require_role(*FINANCE_ROLES))],
)
def patch_subscription(
    subscription_id: int,
    payload: SubscriptionUpdate,
    db: Session = Depends(get_db),
) -> SubscriptionResponse:
    """Update a subscription (Finance and Admin only)."""
    return update_subscription_record(db, subscription_id, payload)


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
    dependencies=[Depends(require_role(*FINANCE_ROLES))],
)
def create_usage_record(
    payload: UsageRecordCreate,
    db: Session = Depends(get_db),
) -> UsageRecordResponse:
    """Create a usage record (Finance and Admin only)."""
    return create_usage_record_entry(db, payload)


@router.patch(
    "/usage-records/{record_id}",
    response_model=UsageRecordResponse,
    dependencies=[Depends(require_role(*FINANCE_ROLES))],
)
def patch_usage_record(
    record_id: int,
    payload: UsageRecordUpdate,
    db: Session = Depends(get_db),
) -> UsageRecordResponse:
    """Update a usage record (Finance and Admin only)."""
    return update_usage_record_entry(db, record_id, payload)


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
    dependencies=[Depends(require_role(*FINANCE_ROLES))],
)
def generate_invoice(
    payload: InvoiceGenerateRequest,
    db: Session = Depends(get_db),
) -> InvoiceResponse:
    """Generate a draft invoice for a subscription period (Finance and Admin only)."""
    return generate_invoice_record(db, payload)
