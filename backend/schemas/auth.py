"""Auth and User account domain Pydantic schemas."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=12, max_length=128)

    @field_validator("password")
    @classmethod
    def validate_password_complexity(cls, v: str) -> str:
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.islower() for c in v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        return v


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # in seconds (900 for 15 mins)
    refresh_token: str


class RefreshTokenRequest(BaseModel):
    refresh_token: str


# Aliases for backward compatibility
RegisterRequest = UserRegister
LoginRequest = UserLogin


class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str | None
    is_verified: bool
    is_admin: bool = False
    plan_type: str | None = None
    region: str
    alias_subdomain: str | None = None
    forwarding_enabled: bool = False
    forwarding_target_email: str | None = None
    created_at: datetime


class AuthSuccessResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserPublic


class UserInboxCreate(BaseModel):
    custom_label: str | None = Field(None, max_length=100)
    domain: str | None = Field(None, max_length=253)
    custom_alias: str | None = Field(None, max_length=64)
    use_subdomain: bool = False
    folder_id: uuid.UUID | None = None
    is_shared_with_team: bool = False


class UserInboxControlsUpdate(BaseModel):
    is_paused: bool | None = None
    forwarding_enabled: bool | None = None
    custom_label: str | None = Field(None, max_length=100)
    folder_id: uuid.UUID | None = None
    is_shared_with_team: bool | None = None


class UserInboxClaimRequest(BaseModel):
    inbox_id: uuid.UUID
    inbox_access_token: str = Field(..., min_length=8, max_length=512)


class CleanDomainOption(BaseModel):
    domain: str
    kind: str  # default | clean_pool | personal_subdomain | custom
    label: str
    blacklist_status: str = "clean"
    health_status: str = "healthy"


class PrivacyShieldResponse(BaseModel):
    plan_name: str
    alias_subdomain: str | None = None
    subdomain_host: str | None = None
    subdomain_unlocked: bool = False
    clean_pool_unlocked: bool = False
    forwarding_unlocked: bool = False
    forwarding_enabled: bool = False
    forwarding_target_email: str | None = None
    available_domains: list[CleanDomainOption] = Field(default_factory=list)
    paused_inboxes_count: int = 0
    forwarding_inboxes_count: int = 0


class PrivacyShieldUpdate(BaseModel):
    alias_subdomain: str | None = Field(None, max_length=32)
    forwarding_enabled: bool | None = None
    forwarding_target_email: EmailStr | None = None


class UserUsageResponse(BaseModel):
    inbox_count: int
    max_inboxes: int
    message_count: int
    storage_bytes: int
    max_storage_bytes: int = 1_073_741_824
    max_custom_domains: int = 0
    custom_domain_count: int = 0
    max_team_seats: int = 1
    team_seats_used: int = 1
    api_rate_limit_per_min: int = 60
    audit_logs_retention_days: int = 0
    secure_sharing_configurable: bool = False
    priority_support: bool = False
    max_wildcard_aliases: int = 0
    features: dict[str, bool] = {}
    feature_limits: dict[str, int] = {}
    api_request_count_7d: int = 0
    plan_name: str
    retention_seconds: int


class UserSettingsUpdate(BaseModel):
    email: EmailStr | None = None
