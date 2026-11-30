"""
FastAPI application factory.

Security notes:
- CORS is restricted to configured origins only.
- No send/reply/forward/SMTP-relay endpoints exist anywhere in this application.
- Email body content is never logged.
- Internal endpoints (/internal/*) must NOT be exposed via Nginx.
"""
from __future__ import annotations

import time
import uuid
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse, RedirectResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import select

import models  # noqa: F401
from billing.stripe_client import PLAN_PRICING
from config import get_settings
from database import AsyncSessionLocal, Base, engine
from models import Plan, SystemSetting, User
from rate_limiter import limiter
from routers import (
    abuse,
    admin,
    api_keys,
    auth,
    billing,
    domains,
    health,
    inboxes,
    internal,
    messages,
    tier_extras,
    users,
    webhooks,
    websocket,
)

logger = structlog.get_logger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events."""
    logger.info("startup", env=settings.app_env, region=settings.region)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

            # SQLite migration check: Ensure new columns exist on users, plans, and messages tables
            def _run_sqlite_schema_updates(connection):
                try:
                    cursor = connection.connection.cursor()
                    # users table: is_admin & privacy shield columns
                    cursor.execute("PRAGMA table_info(users)")
                    cols = [col[1] for col in cursor.fetchall()]
                    if cols:
                        if "is_admin" not in cols:
                            cursor.execute("ALTER TABLE users ADD COLUMN is_admin BOOLEAN NOT NULL DEFAULT 0")
                        if "alias_subdomain" not in cols:
                            cursor.execute("ALTER TABLE users ADD COLUMN alias_subdomain VARCHAR(63)")
                            cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_alias_subdomain ON users (alias_subdomain)")
                        if "forwarding_enabled" not in cols:
                            cursor.execute("ALTER TABLE users ADD COLUMN forwarding_enabled BOOLEAN NOT NULL DEFAULT 0")
                        if "forwarding_target_email" not in cols:
                            cursor.execute("ALTER TABLE users ADD COLUMN forwarding_target_email VARCHAR(254)")

                    # inboxes table: kill-switch pause, owner forwarding toggle, grace vault, folder & share password
                    cursor.execute("PRAGMA table_info(inboxes)")
                    i_cols = [col[1] for col in cursor.fetchall()]
                    if i_cols:
                        new_inbox_cols = [
                            ("is_paused", "BOOLEAN NOT NULL DEFAULT 0"),
                            ("forwarding_enabled", "BOOLEAN NOT NULL DEFAULT 0"),
                            ("share_password_hash", "VARCHAR(64)"),
                            ("grace_expires_at", "DATETIME"),
                            ("folder_id", "CHAR(36)"),
                            ("is_shared_with_team", "BOOLEAN NOT NULL DEFAULT 0"),
                        ]
                        for c_name, c_def in new_inbox_cols:
                            if c_name not in i_cols:
                                cursor.execute(f"ALTER TABLE inboxes ADD COLUMN {c_name} {c_def}")

                    # domains table: clean rotating consumer domain pool flag & plan assignment list
                    cursor.execute("PRAGMA table_info(domains)")
                    d_cols = [col[1] for col in cursor.fetchall()]
                    if d_cols:
                        if "is_clean_pool" not in d_cols:
                            cursor.execute("ALTER TABLE domains ADD COLUMN is_clean_pool BOOLEAN NOT NULL DEFAULT 0")
                        if "allowed_plans" not in d_cols:
                            cursor.execute("ALTER TABLE domains ADD COLUMN allowed_plans TEXT DEFAULT NULL")

                    # plans table: tier capabilities & limitations
                    cursor.execute("PRAGMA table_info(plans)")
                    p_cols = [col[1] for col in cursor.fetchall()]
                    if p_cols:
                        new_plan_cols = [
                            ("max_storage_bytes", "INTEGER NOT NULL DEFAULT 1073741824"),
                            ("max_custom_domains", "INTEGER NOT NULL DEFAULT 0"),
                            ("max_team_seats", "INTEGER NOT NULL DEFAULT 1"),
                            ("api_rate_limit_per_min", "INTEGER NOT NULL DEFAULT 60"),
                            ("otp_extraction_tier", "VARCHAR(20) NOT NULL DEFAULT 'basic'"),
                            ("auth_signals_tier", "VARCHAR(20) NOT NULL DEFAULT 'basic'"),
                            ("audit_logs_retention_days", "INTEGER NOT NULL DEFAULT 0"),
                            ("secure_sharing_configurable", "BOOLEAN NOT NULL DEFAULT 0"),
                            ("priority_support", "BOOLEAN NOT NULL DEFAULT 0"),
                            ("max_wildcard_aliases", "INTEGER NOT NULL DEFAULT 0"),
                            ("features", "TEXT NOT NULL DEFAULT '{}'"),
                            ("feature_limits", "TEXT NOT NULL DEFAULT '{}'"),
                            ("price_usd_monthly", "FLOAT DEFAULT 0.0"),
                        ]
                        for c_name, c_def in new_plan_cols:
                            if c_name not in p_cols:
                                cursor.execute(f"ALTER TABLE plans ADD COLUMN {c_name} {c_def}")
                        cursor.execute("UPDATE plans SET max_wildcard_aliases = 100 WHERE name = 'personal' AND max_wildcard_aliases = 0")
                        cursor.execute("UPDATE plans SET max_wildcard_aliases = 500 WHERE name = 'plus' AND max_wildcard_aliases = 0")
                        cursor.execute("UPDATE plans SET max_wildcard_aliases = -1 WHERE name = 'pro' AND max_wildcard_aliases = 0")

                    # Backfill initial price_usd_monthly if unpopulated
                    cursor.execute("UPDATE plans SET price_usd_monthly = 0.0 WHERE name = 'free' AND (price_usd_monthly IS NULL OR price_usd_monthly = 0.0)")
                    cursor.execute("UPDATE plans SET price_usd_monthly = 2.99 WHERE name IN ('personal', 'basic') AND (price_usd_monthly IS NULL OR price_usd_monthly = 0.0)")
                    cursor.execute("UPDATE plans SET price_usd_monthly = 5.99 WHERE name IN ('plus', 'premium') AND (price_usd_monthly IS NULL OR price_usd_monthly = 0.0)")
                    cursor.execute("UPDATE plans SET price_usd_monthly = 14.99 WHERE name IN ('pro', 'business') AND (price_usd_monthly IS NULL OR price_usd_monthly = 0.0)")

                    # messages & attachments tables: dmarc_status, auth_signatures_detail, pin, cards, raw_headers, extracted_text
                    cursor.execute("PRAGMA table_info(messages)")
                    m_cols = [col[1] for col in cursor.fetchall()]
                    if m_cols:
                        if "dmarc_status" not in m_cols:
                            cursor.execute("ALTER TABLE messages ADD COLUMN dmarc_status VARCHAR(20) DEFAULT 'none'")
                        if "auth_signatures_detail" not in m_cols:
                            cursor.execute("ALTER TABLE messages ADD COLUMN auth_signatures_detail TEXT DEFAULT '{}'")
                        if "is_pinned" not in m_cols:
                            cursor.execute("ALTER TABLE messages ADD COLUMN is_pinned BOOLEAN NOT NULL DEFAULT 0")
                        if "structured_cards" not in m_cols:
                            cursor.execute("ALTER TABLE messages ADD COLUMN structured_cards TEXT DEFAULT '{}'")
                        if "raw_headers" not in m_cols:
                            cursor.execute("ALTER TABLE messages ADD COLUMN raw_headers TEXT DEFAULT '{}'")

                    cursor.execute("PRAGMA table_info(attachments)")
                    a_cols = [col[1] for col in cursor.fetchall()]
                    if a_cols and "extracted_text" not in a_cols:
                        cursor.execute("ALTER TABLE attachments ADD COLUMN extracted_text TEXT")

                    # Consumer Plan naming migration: basic -> personal, premium -> plus, business -> pro
                    cursor.execute("UPDATE plans SET name = 'personal', display_name = 'Personal Plan' WHERE name = 'basic'")
                    cursor.execute("UPDATE plans SET name = 'plus', display_name = 'Plus Family Plan' WHERE name = 'premium'")
                    cursor.execute("UPDATE plans SET name = 'pro', display_name = 'Pro Developer Plan' WHERE name = 'business'")
                    cursor.execute("UPDATE plans SET display_name = 'Plus Family Plan' WHERE name = 'plus' AND display_name = 'Plus Plan'")
                    cursor.execute("UPDATE plans SET display_name = 'Pro Developer Plan' WHERE name = 'pro' AND display_name = 'Pro Plan'")
                    cursor.execute("UPDATE inboxes SET plan_type = 'personal' WHERE plan_type = 'basic'")
                    cursor.execute("UPDATE inboxes SET plan_type = 'plus' WHERE plan_type = 'premium'")
                    cursor.execute("UPDATE inboxes SET plan_type = 'pro' WHERE plan_type = 'business'")
                except Exception as e:
                    logger.warning("sqlite_schema_update_skipped", error=str(e))

            await conn.run_sync(_run_sqlite_schema_updates)

            # PostgreSQL column upgrades for existing deployments
            if conn.dialect.name == "postgresql":
                from sqlalchemy import text
                await conn.execute(text("ALTER TABLE domains ADD COLUMN IF NOT EXISTS is_clean_pool BOOLEAN NOT NULL DEFAULT FALSE"))
                await conn.execute(text("ALTER TABLE domains ADD COLUMN IF NOT EXISTS allowed_plans JSONB DEFAULT NULL"))

        async with AsyncSessionLocal() as session:
            from billing.features import DEFAULT_WILDCARD_CAPS, default_features_for_plan, default_limits_for_plan

            # 1. Seed canonical subscription plans (Free, Personal, Plus, Pro) without overwriting Admin edits
            res = await session.execute(select(Plan))
            all_db_plans = res.scalars().all()
            plan_by_name = {p.name: p for p in all_db_plans}
            canonical_plan_names = ("free", "personal", "plus", "pro")
            for name in canonical_plan_names:
                data = PLAN_PRICING[name]
                if name not in plan_by_name:
                    new_plan = Plan(
                        id=uuid.uuid4(),
                        name=name,
                        display_name=data["display_name"],
                        max_inboxes=data["max_inboxes"],
                        retention_seconds=data["retention_seconds"],
                        max_message_size_bytes=data["max_message_size_bytes"],
                        max_storage_bytes=data["max_storage_bytes"],
                        max_custom_domains=data["max_custom_domains"],
                        max_team_seats=data["max_team_seats"],
                        api_access=data["api_access"],
                        api_rate_limit_per_min=data["api_rate_limit_per_min"],
                        webhook_access=data["webhook_access"],
                        custom_domain_access=data["custom_domain_access"],
                        price_usd_monthly=data.get("price_usd_monthly", 0.0),
                        price_inr_monthly=data["price_inr_monthly"],
                        otp_extraction_tier=data["otp_extraction_tier"],
                        auth_signals_tier=data["auth_signals_tier"],
                        audit_logs_retention_days=data["audit_logs_retention_days"],
                        secure_sharing_configurable=data["secure_sharing_configurable"],
                        priority_support=data["priority_support"],
                        max_wildcard_aliases=DEFAULT_WILDCARD_CAPS.get(name, 0),
                        features=default_features_for_plan(name),
                        feature_limits=default_limits_for_plan(name),
                        is_active=True,
                    )
                    session.add(new_plan)
                    plan_by_name[name] = new_plan

            # Remove stale unreferenced alias rows (basic/premium/business) when canonical rows exist
            alias_to_canonical = {"basic": "personal", "premium": "plus", "business": "pro"}
            for legacy_name, canonical_name in alias_to_canonical.items():
                legacy_plan = plan_by_name.get(legacy_name)
                canonical_plan = plan_by_name.get(canonical_name)
                if legacy_plan and canonical_plan:
                    ref_res = await session.execute(select(User).where(User.plan_id == legacy_plan.id))
                    for ref_user in ref_res.scalars().all():
                        ref_user.plan_id = canonical_plan.id
                    await session.flush()
                    await session.delete(legacy_plan)
            await session.commit()

            # 2. Seed superadmin user
            res_admin = await session.execute(select(User).where(User.email == "admin@tempmail.dev"))
            admin_user = res_admin.scalar_one_or_none()
            if not admin_user:
                from auth.security import hash_password
                res_pro_plan = await session.execute(select(Plan).where(Plan.name.in_(["pro", "business"])))
                pro_plan = res_pro_plan.scalar_one_or_none()
                session.add(
                    User(
                        id=uuid.uuid4(),
                        email="admin@tempmail.dev",
                        password_hash=hash_password("Password12345!"),
                        is_active=True,
                        is_verified=True,
                        is_admin=True,
                        plan_id=pro_plan.id if pro_plan else None,
                        region="in-1",
                    )
                )
            elif not admin_user.is_admin:
                admin_user.is_admin = True

            # 3. Seed default system settings
            default_settings = [
                {
                    "key": "feature_flags",
                    "category": "features",
                    "description": "Global feature availability toggles",
                    "value": {
                        "gemini_ai_enabled": True,
                        "guest_inboxes_enabled": True,
                        "registrations_allowed": True,
                        "custom_domains_enabled": True,
                        "maintenance_mode": False,
                    },
                },
                {
                    "key": "retention_policies",
                    "category": "retention",
                    "description": "Default and maximum message retention durations in seconds",
                    "value": {
                        "guest_default_sec": 600,
                        "free_max_sec": 86400,
                        "basic_max_sec": 604800,
                        "premium_max_sec": 2592000,
                        "business_max_sec": 7776000,
                    },
                },
                {
                    "key": "infrastructure_limits",
                    "category": "quotas",
                    "description": "Platform infrastructure rate limits and upload bounds",
                    "value": {
                        "global_max_message_size_bytes": 26214400,
                        "guest_rate_limit_per_min": 60,
                        "api_default_rate_limit_per_min": 120,
                        "max_inboxes_per_guest_ip": 10,
                        "attachment_antivirus_scan": True,
                    },
                },
                {
                    "key": "mail_server_config",
                    "category": "mail",
                    "description": "Mail server routing and verification enforcement",
                    "value": {
                        "mx_priority": 10,
                        "tls_enforced": True,
                        "spf_enforced": True,
                        "dkim_enforced": True,
                        "quarantine_spam_score_threshold": 5.0,
                    },
                },
            ]
            for s_cfg in default_settings:
                res_s = await session.execute(select(SystemSetting).where(SystemSetting.key == s_cfg["key"]))
                if not res_s.scalar_one_or_none():
                    session.add(
                        SystemSetting(
                            key=s_cfg["key"],
                            category=s_cfg["category"],
                            description=s_cfg["description"],
                            value=s_cfg["value"],
                            updated_by="system_init",
                        )
                    )

            # 4. Ensure configured INBOX_DOMAIN (if non-empty and not a reserved public site domain) is registered
            from models import Domain as DomainModel
            from services.privacy_shield_service import is_public_site_domain
            inbox_dom = (settings.inbox_domain or "").lower().strip()
            if inbox_dom and not is_public_site_domain(inbox_dom, settings):
                res_d = await session.execute(select(DomainModel).where(DomainModel.domain == inbox_dom))
                existing_dom = res_d.scalar_one_or_none()
                if not existing_dom:
                    session.add(
                        DomainModel(
                            id=uuid.uuid4(),
                            domain=inbox_dom,
                            is_system_domain=True,
                            is_verified=True,
                            is_clean_pool=False,
                            allowed_plans=["free", "personal", "plus", "pro"],
                            health_status="healthy",
                            region=settings.region,
                        )
                    )

            await session.commit()
    except Exception as exc:
        logger.warning("db_init_warning", error=str(exc))
    yield
    logger.info("shutdown")


def create_app() -> FastAPI:
    swagger_on = settings.swagger_enabled or settings.app_debug or settings.app_env != "production"

    app = FastAPI(
        title="TempMail — Receive-Only Disposable Email Platform API",
        description="""
### 🛡️ Global Receive-Only Disposable Email Platform API
A secure, privacy-first disposable email SaaS platform.

> ⚠️ **Strict Receive-Only Architecture**: This platform **never** sends, replies, forwards, or relays email under any circumstance.

#### Interactive API Testing:
- Click the **Authorize** button below to authenticate with:
  1. **Bearer JWT Token**: `Bearer <token>` (from `/api/v1/auth/login`)
  2. **API Key**: `X-API-Key: tm_live_...` or `Authorization: Bearer tm_live_...` (from `/api/v1/api-keys`)
  3. **Inbox Access Token**: `Bearer <token>` (returned from `/api/v1/inboxes`)
        """,
        version="1.0.0",
        docs_url="/docs" if swagger_on else None,
        redoc_url="/redoc" if swagger_on else None,
        openapi_url="/openapi.json" if swagger_on else None,
        swagger_ui_parameters={
            "persistAuthorization": True,
            "displayRequestDuration": True,
            "tryItOutEnabled": True,
            "filter": True,
        },
        lifespan=lifespan,
    )

    if swagger_on:
        @app.get("/api/docs", include_in_schema=False)
        async def api_docs_alias():
            return RedirectResponse(url="/docs")

        @app.get("/api/redoc", include_in_schema=False)
        async def api_redoc_alias():
            return RedirectResponse(url="/redoc")

        @app.get("/api/openapi.json", include_in_schema=False)
        async def api_openapi_alias():
            return RedirectResponse(url="/openapi.json")

        def custom_openapi():
            if app.openapi_schema:
                return app.openapi_schema
            schema = get_openapi(
                title=app.title,
                version=app.version,
                description=app.description,
                routes=app.routes,
            )
            if "components" not in schema:
                schema["components"] = {}
            schema["components"]["securitySchemes"] = {
                "BearerAuth": {
                    "type": "http",
                    "scheme": "bearer",
                    "bearerFormat": "JWT",
                    "description": "Enter your JWT access token or API Key (tm_live_...)",
                },
                "ApiKeyAuth": {
                    "type": "apiKey",
                    "in": "header",
                    "name": "X-API-Key",
                    "description": "Enter your API Key (tm_live_...)",
                },
            }
            schema["security"] = [{"BearerAuth": []}, {"ApiKeyAuth": []}]
            app.openapi_schema = schema
            return app.openapi_schema

        app.openapi = custom_openapi

    # --- Rate limiting ---
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore

    # --- CORS: only configured origins ---
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.app_allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "PATCH", "PUT"],
        allow_headers=["Authorization", "Content-Type", "X-API-Key"],
    )

    # --- Request ID / structured logging middleware ---
    @app.middleware("http")
    async def logging_middleware(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        # Never log Authorization header values or body content
        logger.info(
            "request",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
            client_ip=request.client.host if request.client else None,
        )
        return response

    # --- Global exception handler ---
    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.error("unhandled_exception", exc=str(exc), path=request.url.path)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"error": {"code": "INTERNAL_ERROR", "message": "An unexpected error occurred"}},
        )

    # --- Routers ---
    app.include_router(health.router, prefix="/api/v1", tags=["Health"])
    app.include_router(auth.router, prefix="/api/v1", tags=["Auth"])
    app.include_router(users.router, prefix="/api/v1", tags=["Users"])
    app.include_router(inboxes.router, prefix="/api/v1", tags=["Inboxes"])
    app.include_router(messages.router, prefix="/api/v1", tags=["Messages"])
    app.include_router(abuse.router, prefix="/api/v1", tags=["Abuse"])
    app.include_router(billing.router, prefix="/api/v1", tags=["Billing"])
    app.include_router(api_keys.router, prefix="/api/v1", tags=["API Keys"])
    app.include_router(webhooks.router, prefix="/api/v1", tags=["Webhooks"])
    app.include_router(domains.router, prefix="/api/v1", tags=["Custom Domains"])
    app.include_router(admin.router, prefix="/api/v1", tags=["Admin"])
    app.include_router(tier_extras.router, prefix="/api/v1", tags=["Tier Features"])
    app.include_router(websocket.router, prefix="/api/v1", tags=["WebSocket"])
    # Internal router — MUST be blocked at Nginx (not public)
    app.include_router(internal.router, prefix="/internal", tags=["Internal"])

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=settings.app_debug,
        log_config=None,  # structlog handles logging
    )
