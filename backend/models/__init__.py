"""
SQLAlchemy ORM models for the entire platform.

Security notes:
- All PKs are UUID (unpredictable).
- Passwords are NEVER stored; only Argon2id hashes.
- API keys and access tokens are stored as SHA-256 hashes only.
- Email body content is NOT stored here; only the S3 object key.
- expires_at fields are indexed for efficient expiry queries.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------------------
# Plans
# ---------------------------------------------------------------------------


class Plan(Base):
    __tablename__ = "plans"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)  # free | personal | plus | pro
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    max_inboxes: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    retention_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=600)
    max_message_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=10_485_760)  # 10 MB
    api_access: Mapped[bool] = mapped_column(Boolean, default=False)
    webhook_access: Mapped[bool] = mapped_column(Boolean, default=False)
    custom_domain_access: Mapped[bool] = mapped_column(Boolean, default=False)
    price_usd_monthly: Mapped[float | None] = mapped_column(Float, nullable=True, default=0.0)
    price_inr_monthly: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_storage_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=1_073_741_824)  # 1 GB default
    max_custom_domains: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # 0, 5, or -1 (unlimited)
    max_team_seats: Mapped[int] = mapped_column(Integer, nullable=False, default=1)  # 1, 3, or -1 (unlimited)
    api_rate_limit_per_min: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    otp_extraction_tier: Mapped[str] = mapped_column(String(20), nullable=False, default="basic")  # basic | advanced
    auth_signals_tier: Mapped[str] = mapped_column(String(20), nullable=False, default="basic")  # basic | advanced
    audit_logs_retention_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # 0, 7, or 90
    secure_sharing_configurable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    priority_support: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    max_wildcard_aliases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # 0, 100, 500, or -1
    features: Mapped[dict[str, bool]] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=dict, nullable=False)
    feature_limits: Mapped[dict[str, int]] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str | None] = mapped_column(String(254), unique=True, nullable=True, index=True)
    # Argon2id hash — plaintext password is NEVER stored
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    totp_secret_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)  # encrypted at rest
    plan_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("plans.id"), nullable=True)
    stripe_customer_id: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True, index=True)
    region: Mapped[str] = mapped_column(String(20), nullable=False, default="in-1")
    alias_subdomain: Mapped[str | None] = mapped_column(String(63), unique=True, nullable=True, index=True)
    forwarding_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    forwarding_target_email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow, server_default=func.now())

    plan: Mapped[Plan | None] = relationship("Plan", lazy="joined")
    inboxes: Mapped[list[Inbox]] = relationship("Inbox", back_populates="user", cascade="all, delete-orphan")
    sessions: Mapped[list[UserSession]] = relationship("UserSession", back_populates="user", cascade="all, delete-orphan")
    subscriptions: Mapped[list[Subscription]] = relationship("Subscription", back_populates="user")
    api_keys: Mapped[list[ApiKey]] = relationship("ApiKey", back_populates="user", cascade="all, delete-orphan")
    organization_members: Mapped[list[TeamMember]] = relationship("TeamMember", foreign_keys="TeamMember.organization_user_id", back_populates="organization", cascade="all, delete-orphan")
    team_memberships: Mapped[list[TeamMember]] = relationship("TeamMember", foreign_keys="TeamMember.member_user_id", back_populates="member")


# ---------------------------------------------------------------------------
# User Sessions
# ---------------------------------------------------------------------------


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # Token hash only — raw token is NEVER stored
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(nullable=False, index=True)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)

    user: Mapped[User] = relationship("User", back_populates="sessions")


# ---------------------------------------------------------------------------
# Inboxes
# ---------------------------------------------------------------------------


class Inbox(Base):
    __tablename__ = "inboxes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    address: Mapped[str] = mapped_column(String(254), nullable=False)
    # Public inboxes have no user_id. Private inboxes require auth.
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    # access_token_hash: SHA-256 of the raw token used to access this public inbox
    access_token_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    plan_type: Mapped[str] = mapped_column(String(20), nullable=False, default="free")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")  # active|expired|deleted
    region: Mapped[str] = mapped_column(String(20), nullable=False, default="in-1")
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(nullable=False, index=True)
    custom_label: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    forwarding_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    share_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    share_token_expires_at: Mapped[datetime | None] = mapped_column(nullable=True)
    share_password_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    grace_expires_at: Mapped[datetime | None] = mapped_column(nullable=True, index=True)
    folder_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("family_folders.id", ondelete="SET NULL"), nullable=True)
    is_shared_with_team: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped[User | None] = relationship("User", back_populates="inboxes")
    messages: Mapped[list[Message]] = relationship("Message", back_populates="inbox", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("address", name="uq_inbox_address"),
        Index("ix_inboxes_expires_at_status", "expires_at", "status"),
    )


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    inbox_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("inboxes.id", ondelete="CASCADE"), nullable=False, index=True)
    # SHA-256 of the raw Message-ID header for idempotent processing
    message_id_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    from_address: Mapped[str | None] = mapped_column(String(254), nullable=True)
    from_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    subject: Mapped[str | None] = mapped_column(Text, nullable=True)
    received_at: Mapped[datetime] = mapped_column(nullable=False, index=True)
    # S3 object key for sanitized HTML body — content is NOT in DB
    body_html_object_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    # S3 object key for plain-text body
    body_text_object_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    spam_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_spam: Mapped[bool] = mapped_column(Boolean, default=False)
    is_quarantined: Mapped[bool] = mapped_column(Boolean, default=False)
    has_attachments: Mapped[bool] = mapped_column(Boolean, default=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    otp_detected: Mapped[bool] = mapped_column(Boolean, default=False)
    otp_code: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    otp_service: Mapped[str | None] = mapped_column(String(50), nullable=True)
    otp_expiry_hint: Mapped[str | None] = mapped_column(String(50), nullable=True)
    verification_link_detected: Mapped[bool] = mapped_column(Boolean, default=False)
    tracking_pixels_stripped: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_starred: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    tags: Mapped[list[str]] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=list, nullable=False)
    spf_status: Mapped[str | None] = mapped_column(String(20), nullable=True, default="none")
    dkim_status: Mapped[str | None] = mapped_column(String(20), nullable=True, default="none")
    dmarc_status: Mapped[str | None] = mapped_column(String(20), nullable=True, default="none")
    auth_signatures_detail: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=dict, nullable=False)
    structured_cards: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=dict, nullable=False)
    raw_headers: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=dict, nullable=False)
    is_suspicious_phishing: Mapped[bool] = mapped_column(Boolean, default=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(30), default="transactional", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(nullable=False, index=True)
    region: Mapped[str] = mapped_column(String(20), nullable=False, default="in-1")

    inbox: Mapped[Inbox] = relationship("Inbox", back_populates="messages")
    attachments: Mapped[list[Attachment]] = relationship("Attachment", back_populates="message", cascade="all, delete-orphan", lazy="selectin")

    __table_args__ = (
        Index("ix_messages_inbox_received", "inbox_id", "received_at"),
    )


# ---------------------------------------------------------------------------
# Attachments
# ---------------------------------------------------------------------------


class Attachment(Base):
    __tablename__ = "attachments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    message_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("messages.id", ondelete="CASCADE"), nullable=False, index=True)
    # Original filename stored for display only — storage key is an opaque UUID
    original_filename: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(255), nullable=True)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Opaque S3 object key — not the original filename
    object_key: Mapped[str] = mapped_column(Text, nullable=False)
    scan_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")  # pending|clean|infected|error
    is_quarantined: Mapped[bool] = mapped_column(Boolean, default=False)
    extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())

    message: Mapped[Message] = relationship("Message", back_populates="attachments")


# ---------------------------------------------------------------------------
# Domains
# ---------------------------------------------------------------------------


class Domain(Base):
    __tablename__ = "domains"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    domain: Mapped[str] = mapped_column(String(253), unique=True, nullable=False, index=True)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verification_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_system_domain: Mapped[bool] = mapped_column(Boolean, default=False)  # platform-managed vs user custom
    is_clean_pool: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    allowed_plans: Mapped[list | None] = mapped_column(JSON().with_variant(JSONB, "postgresql"), nullable=True, default=None)
    region: Mapped[str] = mapped_column(String(20), nullable=False, default="in-1")
    health_status: Mapped[str] = mapped_column(String(20), nullable=False, default="healthy")  # healthy|warning|error
    health_details: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, "postgresql"), nullable=False, default=dict)
    is_disposable_risk: Mapped[bool] = mapped_column(Boolean, default=False)
    blacklist_status: Mapped[str] = mapped_column(String(20), default="clean", nullable=False)  # clean|listed|warning
    blacklist_details: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=dict, nullable=False)
    smtp_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_health_check_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())


# ---------------------------------------------------------------------------
# Regional Routes
# ---------------------------------------------------------------------------


class RegionalRoute(Base):
    __tablename__ = "regional_routes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    domain_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("domains.id", ondelete="CASCADE"), nullable=False)
    region: Mapped[str] = mapped_column(String(20), nullable=False)
    mx_host: Mapped[str] = mapped_column(String(253), nullable=False)
    mx_priority: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())


# ---------------------------------------------------------------------------
# API Keys
# ---------------------------------------------------------------------------


class ApiKey(Base):
    __tablename__ = "api_keys"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    # SHA-256 hash of the raw API key — raw key is NEVER stored after creation
    key_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    key_prefix: Mapped[str] = mapped_column(String(10), nullable=False)  # for display (e.g. "tm_abc123...")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_used_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())
    expires_at: Mapped[datetime | None] = mapped_column(nullable=True)

    user: Mapped[User] = relationship("User", back_populates="api_keys")


# ---------------------------------------------------------------------------
# Subscriptions
# ---------------------------------------------------------------------------


class Subscription(Base):
    __tablename__ = "subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("plans.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")  # active|cancelled|past_due
    payment_provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    provider_subscription_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    current_period_start: Mapped[datetime | None] = mapped_column(nullable=True)
    current_period_end: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())

    user: Mapped[User] = relationship("User", back_populates="subscriptions")
    plan: Mapped[Plan] = relationship("Plan")


# ---------------------------------------------------------------------------
# Webhook Endpoints
# ---------------------------------------------------------------------------


class WebhookEndpoint(Base):
    __tablename__ = "webhook_endpoints"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    # HMAC signing secret — stored encrypted at rest; never exposed after creation
    secret_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    events: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())


# ---------------------------------------------------------------------------
# Webhook Events
# ---------------------------------------------------------------------------


class WebhookEvent(Base):
    __tablename__ = "webhook_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    endpoint_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("webhook_endpoints.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    delivered: Mapped[bool] = mapped_column(Boolean, default=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_attempted_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())


# ---------------------------------------------------------------------------
# Usage Records
# ---------------------------------------------------------------------------


class UsageRecord(Base):
    __tablename__ = "usage_records"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    event_metadata: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)
    region: Mapped[str] = mapped_column(String(20), nullable=False, default="in-1")
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())


# ---------------------------------------------------------------------------
# Abuse Reports
# ---------------------------------------------------------------------------


class AbuseReport(Base):
    __tablename__ = "abuse_reports"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    reporter_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    reported_inbox_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("inboxes.id", ondelete="SET NULL"), nullable=True)
    report_type: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())


# ---------------------------------------------------------------------------
# Audit Logs
# ---------------------------------------------------------------------------


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    resource_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    # metadata must NEVER contain email body content
    event_metadata: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now(), index=True)


# ---------------------------------------------------------------------------
# Security Events
# ---------------------------------------------------------------------------


class SecurityEvent(Base):
    __tablename__ = "security_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="info")  # info|low|medium|high|critical
    source_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now(), index=True)


# ---------------------------------------------------------------------------
# System Settings & Feature Flags
# ---------------------------------------------------------------------------


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False, default="general")  # quotas|retention|security|features|mail
    updated_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow, server_default=func.now())


# ---------------------------------------------------------------------------
# Email Processing Failure Logs
# ---------------------------------------------------------------------------


class EmailFailureLog(Base):
    __tablename__ = "email_failure_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    recipient: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    sender: Mapped[str | None] = mapped_column(String(255), nullable=True)
    subject: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reason: Mapped[str] = mapped_column(String(100), nullable=False)  # parsing_error|rate_limited|size_exceeded|domain_inactive|quarantine
    error_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now(), index=True)


# ---------------------------------------------------------------------------
# Team Members
# ---------------------------------------------------------------------------


class TeamMember(Base):
    __tablename__ = "team_members"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    member_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    invite_email: Mapped[str] = mapped_column(String(254), nullable=False)
    invite_token: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="member")  # owner | admin | member | viewer
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")  # pending | active
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())

    organization: Mapped[User] = relationship("User", foreign_keys=[organization_user_id], back_populates="organization_members")
    member: Mapped[User | None] = relationship("User", foreign_keys=[member_user_id], back_populates="team_memberships")


# ---------------------------------------------------------------------------
# Personal / Plus Family / Pro Developer Tier Extension Models
# ---------------------------------------------------------------------------


class AliasMerchantLedger(Base):
    """Site-to-Alias ('Where Used') ledger tracking sender merchants per alias inbox."""

    __tablename__ = "alias_merchant_ledger"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    inbox_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("inboxes.id", ondelete="CASCADE"), nullable=False, index=True)
    alias_address: Mapped[str] = mapped_column(String(254), nullable=False)
    sender_domain: Mapped[str] = mapped_column(String(253), nullable=False)
    service_name: Mapped[str] = mapped_column(String(100), nullable=False)
    message_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_muted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    first_seen_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())

    __table_args__ = (
        UniqueConstraint("inbox_id", "sender_domain", name="uq_ledger_inbox_sender_domain"),
    )


class InboundRule(Base):
    """Personal+ lightweight inbound triage rules (auto-tag, mute push, or auto-drop)."""

    __tablename__ = "inbound_rules"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    match_field: Mapped[str] = mapped_column(String(20), nullable=False, default="from")  # from | subject | to
    match_value: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str] = mapped_column(String(20), nullable=False, default="auto_tag")  # auto_tag | mute_push | auto_drop
    action_tag: Mapped[str | None] = mapped_column(String(30), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())


class FamilyFolder(Base):
    """Plus Family+ member-scoped shared household collections (Bills, Travel, School)."""

    __tablename__ = "family_folders"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    icon: Mapped[str] = mapped_column(String(16), nullable=False, default="📁")
    is_shared: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    allowed_member_ids: Mapped[list[str]] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())


class ChatBridge(Base):
    """One-way outbound HTTP chat alert bridge (Telegram / Discord / Slack)."""

    __tablename__ = "chat_bridges"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(20), nullable=False)  # telegram | discord | slack
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    webhook_url_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    redact_sensitive: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    otp_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    folder_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("family_folders.id", ondelete="SET NULL"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())


class SmsWebhookBridge(Base):
    """Bring-Your-Own SMS-Webhook Bridge for mirroring user Android/Twilio SMS OTPs into Shared OTP Vault."""

    __tablename__ = "sms_webhook_bridges"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    bridge_token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    bridge_prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())


class SmsOtpEntry(Base):
    """Inbound SMS OTP entry delivered via a user's BYO SMS-Webhook Bridge."""

    __tablename__ = "sms_otp_entries"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    bridge_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("sms_webhook_bridges.id", ondelete="CASCADE"), nullable=False, index=True)
    sender: Mapped[str] = mapped_column(String(100), nullable=False)
    body_preview: Mapped[str] = mapped_column(String(255), nullable=False)
    otp_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    otp_service: Mapped[str | None] = mapped_column(String(50), nullable=True)
    received_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now(), index=True)


class ExtractionSchema(Base):
    """Pro Developer reusable JSON Schema field extractors."""

    __tablename__ = "extraction_schemas"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    fields_spec: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())


class QaPortal(Base):
    """Pro Developer branded multi-inbox read-only QA Guest Portal."""

    __tablename__ = "qa_portals"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    portal_token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    passcode_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    inbox_ids: Mapped[list[str]] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=list, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())


class SupportTicket(Base):
    """Customer & VIP Priority Support Desk backed by persistent DB storage."""

    __tablename__ = "support_tickets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    topic: Mapped[str] = mapped_column(String(150), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="standard")  # standard | priority_24h | vip_1h
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")  # open | in_progress | resolved
    sla_target_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=48)
    created_at: Mapped[datetime] = mapped_column(default=utcnow, server_default=func.now())



