import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel


class CreateCheckoutRequest(BaseModel):
    plan_tier: str  # pro | elite
    billing_period: str = "monthly"  # monthly | yearly


class CheckoutResponse(BaseModel):
    checkout_url: str


class SubscriptionResponse(BaseModel):
    id: uuid.UUID
    plan_tier: str
    billing_source: str
    status: str
    price_brl: Decimal | None
    billing_period: str | None
    current_period_start: datetime | None
    current_period_end: datetime | None
    canceled_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}
