"""Developer platform (API Keys, Webhooks, Custom Domains, DNSBL Telemetry, Team & Audit) Pydantic schemas."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

# ---------------------------------------------------------------------------
# API Key schemas
# ---------------------------------------------------------------------------


class ApiKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    expires_at: datetime | None = None


class ApiKeyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    key_prefix: str
    is_active: bool
    last_used_at: datetime | None
    created_at: datetime
    expires_at: datetime | None


class ApiKeyCreatedResponse(ApiKeyResponse):
    raw_key: str  # Plaintext key returned ONCE upon creation


# ---------------------------------------------------------------------------
# Webhook schemas
# ---------------------------------------------------------------------------


class WebhookEndpointCreate(BaseModel):
    url: str = Field(..., max_length=2048)
    events: list[str] = Field(..., min_length=1)  # e.g. ["message.received", "inbox.expired"]


class WebhookEndpointResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    url: str
    events: list[str]
    is_active: bool
    created_at: datetime


class WebhookCreatedResponse(WebhookEndpointResponse):
    secret: str  # Plaintext secret (whsec_...) returned ONCE upon creation


class WebhookTestResponse(BaseModel):
    success: bool
    status_code: int | None = None
    error: str | None = None


class WebhookEventSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    endpoint_id: uuid.UUID
    event_type: str
    payload: dict = {}
    delivered: bool = False
    attempts: int = 0
    last_attempted_at: datetime | None = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Custom Domain & Health Intelligence schemas
# ---------------------------------------------------------------------------


class DnsInstruction(BaseModel):
    record_type: str  # TXT, MX
    host: str
    value: str
    priority: int | None = None


class DomainCreate(BaseModel):
    domain: str = Field(..., min_length=3, max_length=253)


class DomainResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    domain: str
    is_verified: bool
    is_system_domain: bool
    region: str
    created_at: datetime
    health_status: str = "healthy"
    health_details: dict = {}
    is_disposable_risk: bool = False
    blacklist_status: str = "clean"
    blacklist_details: dict = {}
    smtp_latency_ms: float | None = None
    last_health_check_at: datetime | None = None
    dns_instructions: list[DnsInstruction] = []


class DomainCreatedResponse(DomainResponse):
    verification_token: str


class DomainVerifyResponse(BaseModel):
    domain: str
    is_verified: bool
    message: str


# ---------------------------------------------------------------------------
# Team Collaboration schemas
# ---------------------------------------------------------------------------


class TeamMemberInvite(BaseModel):
    email: EmailStr
    role: str = Field("member", pattern="^(admin|member|viewer)$")


class TeamMemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_user_id: uuid.UUID
    member_user_id: uuid.UUID | None = None
    invite_email: str
    invite_token: str | None = None
    role: str
    status: str
    created_at: datetime


# ---------------------------------------------------------------------------
# Customer Audit Log schemas
# ---------------------------------------------------------------------------


class CustomerAuditLogItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    action: str
    resource_type: str | None = None
    resource_id: str | None = None
    ip_address: str | None = None
    event_metadata: dict = Field(default_factory=dict)
    created_at: datetime


class CustomerAuditLogResponse(BaseModel):
    logs: list[CustomerAuditLogItem]
    retention_days: int
    total_count: int
