"""Inbox domain Pydantic schemas."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field, field_serializer


class InboxCreate(BaseModel):
    """Body for POST /api/v1/inboxes — all fields optional; server decides address."""
    custom_label: str | None = Field(None, max_length=100)
    turnstile_token: str | None = Field(None, max_length=2048)
    domain: str | None = Field(None, max_length=253)


class InboxResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    address: str
    # Raw access token returned ONCE at creation; not stored in DB
    access_token: str | None = None
    plan_type: str
    status: str
    expires_at: datetime
    created_at: datetime
    custom_label: str | None
    is_paused: bool = False
    forwarding_enabled: bool = False
    folder_id: uuid.UUID | None = None
    is_shared_with_team: bool = False
    grace_expires_at: datetime | None = None

    @field_serializer("expires_at", "created_at", "grace_expires_at", when_used="json-unless-none")
    def serialize_datetime(self, dt: datetime) -> str:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()


class InboxStatus(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    address: str
    status: str
    expires_at: datetime
    message_count: int = 0
    unread_count: int = 0

    @field_serializer("expires_at", when_used="json-unless-none")
    def serialize_expires_at(self, dt: datetime) -> str:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()


class InboxShareRequest(BaseModel):
    expires_in_days: int | None = Field(default=None, ge=1, le=90)
    password: str | None = Field(default=None, max_length=128)


class InboxShareTokenResponse(BaseModel):
    share_token: str
    share_url: str
    expires_at: datetime
    is_read_only: bool = True
    is_password_protected: bool = False

    @field_serializer("expires_at", when_used="json-unless-none")
    def serialize_share_expires_at(self, dt: datetime) -> str:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()


class MaskedAliasRequest(BaseModel):
    hint: str | None = Field(default=None, max_length=30)


class MaskedAliasResponse(BaseModel):
    inbox_id: uuid.UUID
    base_address: str
    masked_address: str
    mask_tag: str


class InboxPairResponse(BaseModel):
    inbox_id: uuid.UUID
    address: str
    access_token: str
    plan_type: str
    expires_at: datetime
