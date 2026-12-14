from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Client, Invoice, Subscription, UsageRecord


def get_client(db: Session, client_id: int) -> Client | None:
    """Fetch a client by primary key."""
    return db.get(Client, client_id)


def get_subscription_by_id(db: Session, subscription_id: int) -> Subscription | None:
    """Fetch a subscription by primary key."""
    return db.get(Subscription, subscription_id)


def list_subscriptions(db: Session) -> list[Subscription]:
    """Return all subscriptions ordered by id."""
    return list(db.scalars(select(Subscription).order_by(Subscription.id)).all())


def save_subscription(db: Session, subscription: Subscription) -> Subscription:
    """Persist a subscription record and refresh it."""
    db.add(subscription)
    db.commit()
    db.refresh(subscription)
    return subscription


def get_usage_record_by_id(db: Session, record_id: int) -> UsageRecord | None:
    """Fetch a usage record by primary key."""
    return db.get(UsageRecord, record_id)


def list_usage_records(
    db: Session, subscription_id: int | None = None
) -> list[UsageRecord]:
    """Return usage records ordered by recorded_date and id."""
    stmt = select(UsageRecord).order_by(UsageRecord.recorded_date, UsageRecord.id)
    if subscription_id is not None:
        stmt = stmt.where(UsageRecord.subscription_id == subscription_id)
    return list(db.scalars(stmt).all())


def save_usage_record(db: Session, record: UsageRecord) -> UsageRecord:
    """Persist a usage record and refresh it."""
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def list_usage_records_in_period(
    db: Session,
    subscription_id: int,
    period_start: date,
    period_end: date,
) -> list[UsageRecord]:
    """Return usage records for a subscription within [period_start, period_end]."""
    stmt = (
        select(UsageRecord)
        .where(
            UsageRecord.subscription_id == subscription_id,
            UsageRecord.recorded_date >= period_start,
            UsageRecord.recorded_date <= period_end,
        )
        .order_by(UsageRecord.recorded_date, UsageRecord.id)
    )
    return list(db.scalars(stmt).all())


def list_invoices(db: Session) -> list[Invoice]:
    """Return all invoices ordered by period_start and id."""
    return list(
        db.scalars(select(Invoice).order_by(Invoice.period_start, Invoice.id)).all()
    )


def save_invoice(db: Session, invoice: Invoice) -> Invoice:
    """Persist an invoice record and refresh it."""
    db.add(invoice)
    db.commit()
    db.refresh(invoice)
    return invoice
