"""
Application configuration loaded from environment variables.
Never hardcode secrets — all sensitive values must come from the environment.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- App ---
    app_env: Literal["development", "production"] = "development"
    app_secret_key: str
    app_debug: bool = False
    app_host: str = "0.0.0.0"  # nosec B104: Required for container network binding
    app_port: int = 8000
    app_allowed_origins: list[str] = [
        "http://localhost:5173",
        "http://localhost:8000",
        "http://localhost",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:8000",
    ]

    # --- Swagger / OpenAPI ---
    swagger_enabled: bool = True

    @field_validator("app_allowed_origins", mode="before")
    @classmethod
    def parse_origins(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    # --- Domain ---
    inbox_domain: str = "mail.example.com"
    accepted_domains: list[str] = ["mail.example.com"]
    clean_pool_domains: list[str] = ["shieldinbox.io", "cleanmail.in"]
    public_site_domains: list[str] = []
    forwarding_http_webhook_url: str = ""

    @field_validator("accepted_domains", "clean_pool_domains", "public_site_domains", mode="before")
    @classmethod
    def parse_domains(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [d.strip() for d in v.split(",") if d.strip()]
        return v

    # --- Database ---
    database_url: str

    # --- Redis ---
    redis_url: str = "redis://redis:6379/0"

    # --- Celery ---
    celery_broker_url: str
    celery_result_backend: str

    # --- S3 ---
    s3_endpoint_url: str | None = None
    s3_access_key_id: str
    s3_secret_access_key: str
    s3_bucket_name: str = "tempmail-emails"
    s3_region: str = "us-east-1"
    s3_provider: Literal["minio", "aws"] = "minio"

    # --- Retention (seconds) ---
    retention_free_seconds: int = 600
    retention_basic_seconds: int = 604_800
    retention_premium_seconds: int = 2_592_000
    retention_premium_max_seconds: int = 7_776_000

    # --- Rate limits ---
    rate_limit_inbox_create: str = "10/minute"
    rate_limit_inbox_read: str = "60/minute"
    rate_limit_message_read: str = "120/minute"

    # --- SMTP internal ---
    recipient_validation_url: str = "http://api:8000/internal/validate-recipient"

    # --- Region ---
    region: str = "in-1"

    # --- Spam & Antivirus ---
    rspamd_url: str = "http://rspamd:11333"
    rspamd_enabled: bool = False
    spam_flag_score: float = 6.0
    spam_reject_score: float = 15.0

    clamav_host: str = "clamav"
    clamav_port: int = 3310
    clamav_enabled: bool = False

    # --- Cloudflare Turnstile CAPTCHA ---
    turnstile_secret_key: str = ""
    turnstile_site_key: str = ""

    # --- Stripe Billing & Subscriptions ---
    stripe_secret_key: str = ""
    stripe_publishable_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_id_personal: str = ""
    stripe_price_id_personal_annual: str = ""
    stripe_price_id_plus: str = ""
    stripe_price_id_plus_annual: str = ""
    stripe_price_id_pro: str = ""
    stripe_price_id_pro_annual: str = ""
    stripe_price_id_basic: str = ""
    stripe_price_id_premium: str = ""
    stripe_price_id_business: str = ""
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    staging_smtp_host: str = "127.0.0.1"
    staging_smtp_port: int = 2526
    billing_success_url: str = "http://localhost:5173/dashboard?checkout=success"
    billing_cancel_url: str = "http://localhost:5173/pricing?checkout=cancelled"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
