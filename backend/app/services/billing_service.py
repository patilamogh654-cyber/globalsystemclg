from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Invoice, InvoiceStatus, Subscription, UsageRecord
from app.repositories.billing_repository import (
    get_client,
    get_subscription_by_id,
    get_usage_record_by_id,
    list_invoices,
    list_subscriptions,
    list_usage_records,
    list_usage_records_in_period,
    save_invoice,
    save_subscription,
    save_usage_record,
)
from app.schemas.billing import (
    InvoiceGenerateRequest,
    SubscriptionCreate,
    SubscriptionUpdate,
    UsageRecordCreate,
    UsageRecordUpdate,
)


def create_subscription_record(
    db: Session, payload: SubscriptionCreate
) -> Subscription:
    """Create a subscription for an existing client."""
    if get_client(db, payload.client_id) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid client_id",
        )
    subscription = Subscription(
        client_id=payload.client_id,
        billing_unit=payload.billing_unit,
        rate=payload.rate,
        status=payload.status,
    )
    return save_subscription(db, subscription)


def list_all_subscriptions(db: Session) -> list[Subscription]:
    """List all subscriptions."""
    return list_subscriptions(db)


def update_subscription_record(
    db: Session, subscription_id: int, payload: SubscriptionUpdate
) -> Subscription:
    """Partially update a subscription."""
    subscription = get_subscription_by_id(db, subscription_id)
    if subscription is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subscription not found",
        )

    for field in ("billing_unit", "rate", "status"):
        value = getattr(payload, field)
        if value is not None:
            setattr(subscription, field, value)

    return save_subscription(db, subscription)


def create_usage_record_entry(
    db: Session, payload: UsageRecordCreate
) -> UsageRecord:
    """Create a usage record for an existing subscription."""
    if get_subscription_by_id(db, payload.subscription_id) is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid subscription_id",
        )
    record = UsageRecord(
        subscription_id=payload.subscription_id,
        quantity=payload.quantity,
        recorded_date=payload.recorded_date,
    )
    return save_usage_record(db, record)


def calculate_invoice(
    subscription: Any,
    usage_records_in_period: Iterable[Any],
) -> tuple[int, Decimal]:
    """Pure function: compute (total_usage, total_amount) = total_usage * rate."""
    total_usage = sum(int(record.quantity) for record in usage_records_in_period)
    total_amount = Decimal(total_usage) * Decimal(str(subscription.rate))
    return total_usage, total_amount


def generate_invoice_record(
    db: Session, payload: InvoiceGenerateRequest
) -> Invoice:
    """Generate a draft invoice for a subscription and billing period."""
    if payload.period_start > payload.period_end:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="period_start must be on or before period_end",
        )

    subscription = get_subscription_by_id(db, payload.subscription_id)
    if subscription is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid subscription_id",
        )

    records = list_usage_records_in_period(
        db,
        subscription_id=subscription.id,
        period_start=payload.period_start,
        period_end=payload.period_end,
    )
    total_usage, total_amount = calculate_invoice(subscription, records)

    invoice = Invoice(
        client_id=subscription.client_id,
        subscription_id=subscription.id,
        period_start=payload.period_start,
        period_end=payload.period_end,
        total_usage=total_usage,
        total_amount=total_amount,
        status=InvoiceStatus.DRAFT.value,
    )
    return save_invoice(db, invoice)


def list_all_invoices(db: Session) -> list[Invoice]:
    """List all invoices."""
    return list_invoices(db)


def list_all_usage_records(
    db: Session, subscription_id: int | None = None
) -> list[UsageRecord]:
    """List usage records."""
    return list_usage_records(db, subscription_id=subscription_id)


def update_usage_record_entry(
    db: Session, record_id: int, payload: UsageRecordUpdate
) -> UsageRecord:
    """Partially update a usage record."""
    record = get_usage_record_by_id(db, record_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="UsageRecord not found",
        )

    for field in ("quantity", "recorded_date"):
        value = getattr(payload, field)
        if value is not None:
            setattr(record, field, value)

    return save_usage_record(db, record)


def calculate_invoice(
    subscription: Any,
    usage_records_in_period: Iterable[Any],
) -> tuple[int, Decimal]:
    """Pure function: compute (total_usage, total_amount) = total_usage * rate."""
    total_usage = sum(int(record.quantity) for record in usage_records_in_period)
    total_amount = Decimal(total_usage) * Decimal(str(subscription.rate))
    return total_usage, total_amount


def generate_invoice_record(
    db: Session, payload: InvoiceGenerateRequest
) -> Invoice:
    """Generate a draft invoice for a subscription and billing period."""
    if payload.period_start > payload.period_end:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="period_start must be on or before period_end",
        )

    subscription = get_subscription_by_id(db, payload.subscription_id)
    if subscription is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid subscription_id",
        )

    records = list_usage_records_in_period(
        db,
        subscription_id=subscription.id,
        period_start=payload.period_start,
        period_end=payload.period_end,
    )
    total_usage, total_amount = calculate_invoice(subscription, records)

    invoice = Invoice(
        client_id=subscription.client_id,
        subscription_id=subscription.id,
        period_start=payload.period_start,
        period_end=payload.period_end,
        total_usage=total_usage,
        total_amount=total_amount,
        status=InvoiceStatus.DRAFT.value,
    )
    return save_invoice(db, invoice)


def list_all_invoices(db: Session) -> list[Invoice]:
    """List all invoices."""
    return list_invoices(db)
