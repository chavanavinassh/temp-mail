"""
Administrative schemas for Module F — Admin and Operations Control Center.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Module 1: Dashboard Stats
# ---------------------------------------------------------------------------


class AdminDashboardStats(BaseModel):
    total_inboxes: int
    active_inboxes: int
    total_messages: int
    messages_today: int
    total_users: int
    active_users: int
    paid_subscribers: int
    total_storage_bytes: int
    queue_depth: int
    worker_status: str
    open_abuse_reports: int
    system_domains_count: int
    custom_domains_count: int


# ---------------------------------------------------------------------------
# Module 2: Domain Management
# ---------------------------------------------------------------------------


class AdminDomainItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    domain: str
    is_system: bool
    is_active: bool
    is_verified: bool
    is_clean_pool: bool = False
    allowed_plans: list[str] = Field(default_factory=list)
    verification_token: str | None = None
    health_status: str
    user_id: uuid.UUID | None = None
    user_email: str | None = None
    created_at: datetime


class AdminDomainCreate(BaseModel):
    domain: str = Field(..., min_length=3, max_length=253)
    is_system: bool = True
    is_active: bool = True
    is_clean_pool: bool = False
    allowed_plans: list[str] | None = None


class AdminDomainUpdate(BaseModel):
    is_active: bool | None = None
    is_verified: bool | None = None
    is_system: bool | None = None
    is_clean_pool: bool | None = None
    allowed_plans: list[str] | None = None


# ---------------------------------------------------------------------------
# Module 3: Mail Server Health
# ---------------------------------------------------------------------------


class AdminMailServerHealth(BaseModel):
    celery_status: str
    redis_status: str
    queue_depth: int
    processed_24h: int
    active_workers: int
    broker_latency_ms: float


# ---------------------------------------------------------------------------
# Module 4: Inbox Management
# ---------------------------------------------------------------------------


class AdminInboxSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    address: str
    is_guest: bool
    user_id: uuid.UUID | None = None
    user_email: str | None = None
    status: str
    message_count: int = 0
    created_at: datetime
    expires_at: datetime


class AdminInboxPurgeResponse(BaseModel):
    purged_count: int
    message: str


# ---------------------------------------------------------------------------
# Module 5: User Management
# ---------------------------------------------------------------------------


class AdminUserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str | None
    is_active: bool
    is_verified: bool
    is_admin: bool
    plan_type: str
    inboxes_count: int = 0
    region: str
    created_at: datetime
    updated_at: datetime


class AdminUserStatusUpdate(BaseModel):
    is_active: bool | None = None
    is_admin: bool | None = None


class AdminUserPlanUpdate(BaseModel):
    plan_name: str


# ---------------------------------------------------------------------------
# Module 6: Plan & Subscription Management
# ---------------------------------------------------------------------------


class AdminPlanItem(BaseModel):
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
    price_usd_monthly: float | None = 0.0
    price_inr_monthly: int | None = None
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
    is_active: bool


class AdminPlanUpdate(BaseModel):
    display_name: str | None = None
    max_inboxes: int | None = None
    retention_seconds: int | None = None
    max_message_size_bytes: int | None = None
    api_access: bool | None = None
    webhook_access: bool | None = None
    custom_domain_access: bool | None = None
    price_usd_monthly: float | None = None
    price_inr_monthly: int | None = None
    max_storage_bytes: int | None = None
    max_custom_domains: int | None = None
    max_team_seats: int | None = None
    api_rate_limit_per_min: int | None = None
    otp_extraction_tier: str | None = None
    auth_signals_tier: str | None = None
    audit_logs_retention_days: int | None = None
    secure_sharing_configurable: bool | None = None
    priority_support: bool | None = None
    max_wildcard_aliases: int | None = None
    features: dict[str, bool] | None = None
    feature_limits: dict[str, int] | None = None
    is_active: bool | None = None


# ---------------------------------------------------------------------------
# Module 7: API Key Administration
# ---------------------------------------------------------------------------


class AdminApiKeyItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    user_id: uuid.UUID
    user_email: str | None = None
    key_prefix: str
    rate_limit_per_min: int
    is_active: bool
    last_used_at: datetime | None = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Module 8: Abuse Prevention & Security
# ---------------------------------------------------------------------------


class AdminAbuseReportItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reported_inbox_id: uuid.UUID | None = None
    inbox_address: str | None = None
    report_type: str
    description: str | None = None
    status: str
    reporter_ip: str | None = None
    created_at: datetime


class AdminAbuseReportAction(BaseModel):
    status: str  # resolved | dismissed | investigating
    action_taken: str | None = None
    freeze_inbox: bool = False


class AdminSecurityEventItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_type: str
    severity: str
    source_ip: str | None = None
    user_id: uuid.UUID | None = None
    details: dict[str, Any]
    created_at: datetime


# ---------------------------------------------------------------------------
# Module 9: Email & Failure Monitoring
# ---------------------------------------------------------------------------


class AdminEmailFailureItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    recipient: str
    sender: str | None = None
    subject: str | None = None
    reason: str
    error_details: str | None = None
    source_ip: str | None = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Module 10: Storage Management
# ---------------------------------------------------------------------------


class AdminStorageStats(BaseModel):
    total_attachments: int
    total_storage_bytes: int
    formatted_storage: str
    orphan_attachments: int


class AdminStorageCleanupResponse(BaseModel):
    deleted_count: int
    bytes_reclaimed: int
    message: str


# ---------------------------------------------------------------------------
# Module 11: System Settings & Feature Flags
# ---------------------------------------------------------------------------


class AdminSystemSettingItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    value: dict[str, Any]
    description: str | None = None
    category: str
    updated_by: str | None = None
    updated_at: datetime


class AdminSystemSettingUpdate(BaseModel):
    value: dict[str, Any]
    description: str | None = None


# ---------------------------------------------------------------------------
# Module 12: Audit Trail
# ---------------------------------------------------------------------------


class AdminAuditLogItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_user_id: uuid.UUID | None = None
    actor_email: str | None = None
    action: str
    resource_type: str | None = None
    resource_id: str | None = None
    ip_address: str | None = None
    event_metadata: dict[str, Any]
    created_at: datetime
