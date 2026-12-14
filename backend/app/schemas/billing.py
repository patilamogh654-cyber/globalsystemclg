from datetime import date

from pydantic import BaseModel, ConfigDict

from app.models.billing import InvoiceStatus


class SubscriptionCreate(BaseModel):
    """Payload to create a subscription."""

    client_id: int
    billing_unit: str
    rate: float
    status: str = "active"


class SubscriptionUpdate(BaseModel):
    """Payload to partially update a subscription."""

    billing_unit: str | None = None
    rate: float | None = None
    status: str | None = None


class SubscriptionResponse(BaseModel):
    """Public subscription response schema."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    client_id: int
    billing_unit: str
    rate: float
    status: str


class UsageRecordCreate(BaseModel):
    """Payload to create a usage record."""

    subscription_id: int
    quantity: int
    recorded_date: date


class UsageRecordUpdate(BaseModel):
    """Payload to partially update a usage record."""

    quantity: int | None = None
    recorded_date: date | None = None


class UsageRecordResponse(BaseModel):
    """Public usage record response schema."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    subscription_id: int
    quantity: int
    recorded_date: date


class InvoiceGenerateRequest(BaseModel):
    """Payload to generate an invoice for a subscription period."""

    subscription_id: int
    period_start: date
    period_end: date


class InvoiceResponse(BaseModel):
    """Public invoice response schema."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    client_id: int
    subscription_id: int
    period_start: date
    period_end: date
    total_usage: int
    total_amount: float
    status: InvoiceStatus
