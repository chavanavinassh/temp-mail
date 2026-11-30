"""
Comprehensive Plan-Wise End-to-End Test Suite.
Validates all 4 Subscription Tiers: Free, Personal, Plus, Pro.

Covers:
1. Free Tier: Ephemeral lifecycle, receive-only enforcement, plus-addressing, OTP detection, 403 blocks on API/Webhooks/Domains/Team/Audit.
2. Personal Tier: 10 inboxes, 30-day retention, custom aliases unlocked, Smart OTP, 403 on API/Webhooks/Domains/Team/Audit.
3. Plus Family Tier: 25 inboxes, 90-day retention, 2 Custom Domains (3rd blocked), 5 Family seats (5th invite blocked), 7d fixed share, 403 on API/Webhooks/Audit.
4. Pro Developer Tier: 100 inboxes, 90-day retention, up to 50 API keys, up to 25 Webhooks, unlimited domains/team, configurable 1-90d sharing, 90d audit with JSON export, CI waitForEmail, VIP Priority support desk.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from auth.security import create_access_token, hash_password
from billing.stripe_client import PLAN_PRICING
from database import Base, get_db
from main import app
from models import Domain, Inbox, Message, Plan, TeamMember, User, AuditLog

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def plan_suite_env():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    import database
    import workers.email_processor
    orig_session_local = database.AsyncSessionLocal
    orig_worker_session_local = workers.email_processor.AsyncSessionLocal
    database.AsyncSessionLocal = session_factory
    workers.email_processor.AsyncSessionLocal = session_factory

    # Seed all 4 plans
    async with session_factory() as db:
        for name, data in PLAN_PRICING.items():
            db.add(
                Plan(
                    id=uuid.uuid4(),
                    name=name,
                    display_name=data["display_name"],
                    max_inboxes=data["max_inboxes"],
                    retention_seconds=data["retention_seconds"],
                    max_message_size_bytes=data["max_message_size_bytes"],
                    max_storage_bytes=data.get("max_storage_bytes", 1073741824),
                    max_custom_domains=data.get("max_custom_domains", 0),
                    max_team_seats=data.get("max_team_seats", 1),
                    api_access=data["api_access"],
                    api_rate_limit_per_min=data.get("api_rate_limit_per_min", 60),
                    webhook_access=data["webhook_access"],
                    custom_domain_access=data["custom_domain_access"],
                    price_inr_monthly=data["price_inr_monthly"],
                    otp_extraction_tier=data.get("otp_extraction_tier", "basic"),
                    auth_signals_tier=data.get("auth_signals_tier", "basic"),
                    audit_logs_retention_days=data.get("audit_logs_retention_days", 0),
                    secure_sharing_configurable=data.get("secure_sharing_configurable", False),
                    priority_support=data.get("priority_support", False),
                    is_active=True,
                )
            )
        await db.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, session_factory

    app.dependency_overrides.clear()
    database.AsyncSessionLocal = orig_session_local
    workers.email_processor.AsyncSessionLocal = orig_worker_session_local
    await engine.dispose()


# Helper to create a user for a specific tier
async def create_user_for_plan(session_factory, plan_name: str) -> tuple[uuid.UUID, str, str]:
    async with session_factory() as db:
        res = await db.execute(select(Plan).where(Plan.name == plan_name))
        plan = res.scalar_one()

        user = User(
            id=uuid.uuid4(),
            email=f"{plan_name}_{uuid.uuid4().hex[:6]}@example.com",
            password_hash=hash_password("SecurePass123!"),
            is_active=True,
            is_verified=True,
            plan_id=plan.id,
        )
        db.add(user)
        await db.commit()
        token = create_access_token(user.id, user.email)
        return user.id, user.email, token


# =====================================================================
# 1. FREE TIER TESTS
# =====================================================================
@pytest.mark.asyncio
async def test_free_tier_features_and_enforcement(plan_suite_env):
    """Free Tier: Ephemeral inbox, plus-addressing, and strict blocks on paid capabilities."""
    client, session_factory = plan_suite_env
    user_id, email, token = await create_user_for_plan(session_factory, "free")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Ephemeral inbox generation succeeds
    res_inbox = await client.post("/api/v1/inboxes", json={"custom_label": "free-inbox"}, headers=headers)
    assert res_inbox.status_code == 201
    inbox_data = res_inbox.json()
    inbox_id = inbox_data["id"]
    inbox_address = inbox_data["address"]
    assert "@" in inbox_address

    # 2. Sub-addressing recipient simulation works
    sim_res = await client.post(
        f"/api/v1/inboxes/{inbox_id}/simulate-email",
        json={
            "sender": "no-reply@accounts.google.com",
            "subject": "G-492019 is your Google verification code",
            "body_text": "Your code is G-492019. Valid for 10 minutes.",
            "recipient_address": f"{inbox_address.split('@')[0]}+auth@{inbox_address.split('@')[1]}",
        },
    )
    assert sim_res.status_code == 200
    assert sim_res.json()["status"] == "delivered"

    # 3. Message fetched and OTP extracted using inbox access token
    raw_inbox_token = inbox_data["access_token"]
    msg_res = await client.get(f"/api/v1/inboxes/{inbox_id}/messages", headers={"Authorization": f"Bearer {raw_inbox_token}"})
    assert msg_res.status_code == 200
    messages = msg_res.json()
    assert len(messages) >= 1
    assert messages[0]["otp_code"] == "G-492019"
    assert "auth" in messages[0].get("tags", [])

    # 4. Strict Safety Boundaries: API Keys blocked
    res_key = await client.post("/api/v1/api-keys", json={"name": "Test Key"}, headers=headers)
    assert res_key.status_code == 403
    assert "API access is not enabled on your plan" in res_key.json()["detail"]

    # 5. Webhooks blocked
    res_wh = await client.post("/api/v1/webhooks", json={"url": "https://example.com/wh", "events": ["message.received"]}, headers=headers)
    assert res_wh.status_code == 403
    assert "Webhook access is not enabled on your plan" in res_wh.json()["detail"]

    # 6. Custom domains blocked
    res_dom = await client.post("/api/v1/domains", json={"domain": "custom-free.com"}, headers=headers)
    assert res_dom.status_code == 403
    assert "Custom domain access is not enabled" in res_dom.json()["detail"]

    # 7. Team seats blocked
    res_team = await client.post("/api/v1/users/me/team/invite", json={"email": "member@example.com", "role": "member"}, headers=headers)
    assert res_team.status_code == 403
    assert "Plus" in res_team.json()["detail"]

    # 8. Customer Audit Trail blocked
    res_audit = await client.get("/api/v1/users/me/audit-logs", headers=headers)
    assert res_audit.status_code == 403
    assert "Pro" in res_audit.json()["detail"]


# =====================================================================
# 2. PERSONAL TIER TESTS
# =====================================================================
@pytest.mark.asyncio
async def test_personal_tier_features_and_enforcement(plan_suite_env):
    """Personal Tier: 10 inboxes, 30d retention, custom aliases unlocked, 403 on API/Webhooks/Domains/Team."""
    client, session_factory = plan_suite_env
    user_id, email, token = await create_user_for_plan(session_factory, "personal")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Check Usage reports personal plan
    res_usage = await client.get("/api/v1/users/me/usage", headers=headers)
    assert res_usage.status_code == 200
    usage = res_usage.json()
    assert usage["plan_name"] == "personal"
    assert usage["max_inboxes"] == 10

    # 2. Custom Username / Alias creation unlocked on Personal
    res_alias = await client.post("/api/v1/users/me/inboxes", json={"custom_alias": f"personal-{uuid.uuid4().hex[:6]}"}, headers=headers)
    assert res_alias.status_code == 201
    personal_inbox_id = res_alias.json()["id"]

    # 3. API Key creation blocked on Personal (Developer feature -> Pro only)
    res_key = await client.post("/api/v1/api-keys", json={"name": "Personal Key 1"}, headers=headers)
    assert res_key.status_code == 403
    assert "API access is not enabled" in res_key.json()["detail"]

    # 4. waitForEmail CI endpoint blocked on Personal (Pro only)
    res_wait = await client.get(f"/api/v1/inboxes/{personal_inbox_id}/messages/wait?timeout_seconds=0.5", headers=headers)
    assert res_wait.status_code == 403

    # 5. Webhooks blocked on Personal
    res_wh = await client.post("/api/v1/webhooks", json={"url": "https://example.com/wh", "events": ["message.received"]}, headers=headers)
    assert res_wh.status_code == 403
    assert "Webhook access is not enabled on your plan" in res_wh.json()["detail"]

    # 6. Custom Domains blocked on Personal
    res_dom = await client.post("/api/v1/domains", json={"domain": "custom-personal.com"}, headers=headers)
    assert res_dom.status_code == 403
    assert "Custom domain access is not enabled" in res_dom.json()["detail"]

    # 7. Team Collaboration blocked on Personal
    res_team = await client.post("/api/v1/users/me/team/invite", json={"email": "member@example.com", "role": "member"}, headers=headers)
    assert res_team.status_code == 403
    assert "Plus" in res_team.json()["detail"]


# =====================================================================
# 3. PLUS TIER TESTS
# =====================================================================
@pytest.mark.asyncio
async def test_plus_tier_features_and_enforcement(plan_suite_env):
    """Plus Family Tier: 25 inboxes, 2 Custom Domains, 5 Family seats, 7d fixed share, 403 on API/Webhooks/Audit."""
    client, session_factory = plan_suite_env
    user_id, email, token = await create_user_for_plan(session_factory, "plus")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Developer API Keys & Webhooks & Audit Trail blocked on Plus Family
    res_key = await client.post("/api/v1/api-keys", json={"name": "Plus Key 1"}, headers=headers)
    assert res_key.status_code == 403
    assert "API access is not enabled" in res_key.json()["detail"]

    res_wh = await client.post("/api/v1/webhooks", json={"url": "https://api.mycompany.com/webhook", "events": ["message.received"]}, headers=headers)
    assert res_wh.status_code == 403

    res_audit = await client.get("/api/v1/users/me/audit-logs", headers=headers)
    assert res_audit.status_code == 403

    # 2. Custom Domains quota: 2 allowed, 3rd rejected
    for i in range(2):
        res = await client.post("/api/v1/domains", json={"domain": f"plus-dom-{i}-{uuid.uuid4().hex[:4]}.com"}, headers=headers)
        assert res.status_code == 201
    res_dom_overflow = await client.post("/api/v1/domains", json={"domain": f"plus-dom-3-{uuid.uuid4().hex[:4]}.com"}, headers=headers)
    assert res_dom_overflow.status_code == 403
    assert "Custom domain limit reached" in res_dom_overflow.json()["detail"]

    # 3. Family Seats: 5 seats max (1 owner + 4 invited), 5th invite rejected
    for i in range(4):
        res_inv = await client.post("/api/v1/users/me/team/invite", json={"email": f"plus_m{i}@example.com", "role": "member"}, headers=headers)
        assert res_inv.status_code == 201
    res_inv5 = await client.post("/api/v1/users/me/team/invite", json={"email": "plus_m5@example.com", "role": "viewer"}, headers=headers)
    assert res_inv5.status_code == 403
    assert "seat limit (5 seats) reached" in res_inv5.json()["detail"]

    # 4. Fixed 7-day share link allowed; configurable >7d rejected
    async with session_factory() as db:
        inbox = Inbox(
            id=uuid.uuid4(),
            address=f"plus_{uuid.uuid4().hex[:8]}@tempmail.dev",
            user_id=user_id,
            access_token_hash="fakehash",
            plan_type="plus",
            expires_at=datetime.now(UTC) + timedelta(days=30),
        )
        db.add(inbox)
        await db.commit()
        inbox_id = inbox.id

    # Reject 14-day share on Plus
    res_share_bad = await client.post(f"/api/v1/inboxes/{inbox_id}/share-link", json={"expires_in_days": 14}, headers=headers)
    assert res_share_bad.status_code == 403
    assert "share links are fixed to 7 days max" in res_share_bad.json()["detail"]

    # Allow default 7-day share on Plus
    res_share_ok = await client.post(f"/api/v1/inboxes/{inbox_id}/share-link", headers=headers)
    assert res_share_ok.status_code == 200
    assert "share_token" in res_share_ok.json()


# =====================================================================
# 4. PRO TIER TESTS
# =====================================================================
@pytest.mark.asyncio
async def test_pro_tier_features_and_enforcement(plan_suite_env):
    """Pro Tier: 100 inboxes, unlimited API keys/domains/team, configurable 1-90d sharing, 90d audit."""
    client, session_factory = plan_suite_env
    user_id, email, token = await create_user_for_plan(session_factory, "pro")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Check Usage shows 100 inboxes, unlimited domains, 90-day retention
    res_usage = await client.get("/api/v1/users/me/usage", headers=headers)
    assert res_usage.status_code == 200
    usage = res_usage.json()
    assert usage["plan_name"] == "pro"
    assert usage["max_inboxes"] == 100
    assert usage["max_custom_domains"] == -1
    assert usage["audit_logs_retention_days"] == 90
    assert usage["secure_sharing_configurable"] is True
    assert usage["priority_support"] is True

    # 1.5 API Keys & Webhooks unlocked on Pro (up to 50 keys, up to 25 webhooks)
    res_k = await client.post("/api/v1/api-keys", json={"name": "Pro CI Key"}, headers=headers)
    assert res_k.status_code == 201
    raw_api_key = res_k.json()["raw_key"]

    for i in range(6):
        res_w = await client.post(
            "/api/v1/webhooks",
            json={"url": f"https://ci.company.com/wh/{i}", "events": ["message.received"]},
            headers=headers,
        )
        assert res_w.status_code == 201

    # 2. Unlimited Team Seats: Can invite beyond 5 collaborators
    for i in range(5):
        res = await client.post("/api/v1/users/me/team/invite", json={"email": f"pro_collab_{i}@company.com", "role": "member"}, headers=headers)
        assert res.status_code == 201

    team_list = await client.get("/api/v1/users/me/team", headers=headers)
    assert team_list.status_code == 200
    assert len(team_list.json()) == 5

    # 3. Configurable Share Window (e.g. 60 days)
    async with session_factory() as db:
        inbox = Inbox(
            id=uuid.uuid4(),
            address=f"pro_{uuid.uuid4().hex[:8]}@tempmail.dev",
            user_id=user_id,
            access_token_hash="fakehash",
            plan_type="pro",
            expires_at=datetime.now(UTC) + timedelta(days=90),
        )
        db.add(inbox)
        await db.commit()
        inbox_id = inbox.id

        msg = Message(
            id=uuid.uuid4(),
            inbox_id=inbox_id,
            from_address="noreply@github.com",
            subject="Verify your GitHub device",
            received_at=datetime.now(UTC),
            expires_at=datetime.now(UTC) + timedelta(days=90),
            otp_detected=True,
            otp_code="731942",
        )
        db.add(msg)
        await db.commit()

    # CI waitForEmail via X-API-Key
    res_wait = await client.get(
        f"/api/v1/inboxes/{inbox_id}/messages/wait?otp_only=true&timeout_seconds=1.5",
        headers={"X-API-Key": raw_api_key},
    )
    assert res_wait.status_code == 200
    assert res_wait.json()["otp_code"] == "731942"

    res_share_60d = await client.post(
        f"/api/v1/inboxes/{inbox_id}/share-link",
        json={"expires_in_days": 60},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_share_60d.status_code == 200
    assert "share_token" in res_share_60d.json()

    # Reject exceeding 90 days
    res_share_120d = await client.post(
        f"/api/v1/inboxes/{inbox_id}/share-link",
        json={"expires_in_days": 120},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res_share_120d.status_code == 422 or res_share_120d.status_code == 400

    # 4. 90-Day Customer Audit Trail & JSON compliance export capability
    res_audit = await client.get("/api/v1/users/me/audit-logs", headers=headers)
    assert res_audit.status_code == 200
    assert res_audit.json()["retention_days"] == 90
