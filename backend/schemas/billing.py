"""Billing and Subscription domain Pydantic schemas."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    display_name: str
    max_inboxes: int
    retention_seconds: int
    max_message_size_bytes: int
    api_access: bool
    webhook_access: bool
    custom_domain_access: bool
    max_storage_bytes: int = 1_073_741_824
    max_custom_domains: int = 0
    max_team_seats: int = 1
    api_rate_limit_per_min: int = 60
    otp_extraction_tier: str = "basic"
    auth_signals_tier: str = "basic"
    audit_logs_retention_days: int = 0
    secure_sharing_configurable: bool = False
    priority_support: bool = False
    max_wildcard_aliases: int = 0
    features: dict[str, bool] = {}
    feature_limits: dict[str, int] = {}
    price_usd_monthly: float
    price_inr_monthly: int
    is_active: bool


class CheckoutSessionCreate(BaseModel):
    plan_name: str
    interval: str = "month"
    success_url: str | None = None
    cancel_url: str | None = None


CheckoutSessionRequest = CheckoutSessionCreate


class CheckoutSessionResponse(BaseModel):
    checkout_url: str
    session_id: str


class PortalSessionResponse(BaseModel):
    portal_url: str


class SubscriptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    plan: PlanResponse
    status: str
    payment_provider: str | None = None
    provider_subscription_id: str | None = None
    current_period_start: datetime | None = None
    current_period_end: datetime | None = None
