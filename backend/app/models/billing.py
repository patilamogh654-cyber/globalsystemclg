from datetime import date
from enum import Enum

from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class InvoiceStatus(str, Enum):
    """Allowed statuses for an invoice."""

    DRAFT = "draft"
    SENT = "sent"
    PAID = "paid"
    OVERDUE = "overdue"


ALLOWED_INVOICE_STATUSES_SQL = "status IN ('draft', 'sent', 'paid', 'overdue')"


class Subscription(Base):
    """Client billing subscription model."""

    __tablename__ = "subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(
            "clients.id",
            name="fk_subscriptions_client_id_clients",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    billing_unit: Mapped[str] = mapped_column(String(100), nullable=False)
    rate: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[str] = mapped_column(
        String(50), nullable=False, default="active", server_default="active"
    )

    client = relationship("Client")
    usage_records: Mapped[list["UsageRecord"]] = relationship(
        back_populates="subscription",
        passive_deletes=True,
    )


class UsageRecord(Base):
    """Recorded usage quantity for a subscription."""

    __tablename__ = "usage_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subscription_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(
            "subscriptions.id",
            name="fk_usage_records_subscription_id_subscriptions",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    recorded_date: Mapped[date] = mapped_column(Date, nullable=False)

    subscription: Mapped[Subscription] = relationship(back_populates="usage_records")


class Invoice(Base):
    """Generated billing invoice for a subscription period."""

    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint(ALLOWED_INVOICE_STATUSES_SQL, name="ck_invoices_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    client_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(
            "clients.id",
            name="fk_invoices_client_id_clients",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    subscription_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(
            "subscriptions.id",
            name="fk_invoices_subscription_id_subscriptions",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    total_usage: Mapped[int] = mapped_column(Integer, nullable=False)
    total_amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=InvoiceStatus.DRAFT.value,
        server_default=InvoiceStatus.DRAFT.value,
    )

    client = relationship("Client")
    subscription = relationship("Subscription")
