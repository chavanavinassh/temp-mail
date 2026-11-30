"""
Tests for Phase 5 Stripe Billing and Monetization Engine.
Verifies plan catalog, Stripe Checkout, Portal Sessions, and Webhook dispatching.
"""
from __future__ import annotations

import json
from unittest.mock import patch

import pytest
import pytest_asyncio
import stripe
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from database import Base, get_db
from main import app
from models import AuditLog, Subscription, User

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def billing_fixture():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac, session_factory

    app.dependency_overrides.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.mark.asyncio
async def test_list_plans_returns_all_tiers(billing_fixture):
    """Verify GET /api/v1/billing/plans returns 4 tiers with correct quotas."""
    client, _ = billing_fixture
    res = await client.get("/api/v1/billing/plans")
    assert res.status_code == 200
    plans = res.json()
    assert len(plans) == 4

    plan_map = {p["name"]: p for p in plans}
    assert "free" in plan_map
    assert "personal" in plan_map
    assert "plus" in plan_map
    assert "pro" in plan_map

    personal_plan = plan_map["personal"]
    plus_plan = plan_map["plus"]
    pro_plan = plan_map["pro"]

    assert plan_map["free"]["max_inboxes"] == 1
    assert personal_plan["max_inboxes"] == 10
    assert plus_plan["max_inboxes"] == 25
    assert pro_plan["max_inboxes"] == 100

    assert personal_plan["price_usd_monthly"] == 2.99
    assert plus_plan["price_usd_monthly"] == 5.99
    assert pro_plan["price_usd_monthly"] == 14.99


@pytest.mark.asyncio
async def test_checkout_requires_authentication(billing_fixture):
    """Verify unauthenticated user cannot initiate checkout."""
    client, _ = billing_fixture
    res = await client.post("/api/v1/billing/checkout", json={"plan_name": "personal"})
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_checkout_rejects_free_plan(billing_fixture):
    """Verify user cannot create paid checkout for free tier."""
    client, _ = billing_fixture
    # Register user
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "bill1@example.com", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]

    res = await client.post(
        "/api/v1/billing/checkout",
        json={"plan_name": "free"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 400
    assert "Free" in res.json()["detail"]


@pytest.mark.asyncio
async def test_checkout_rejects_nonexistent_plan(billing_fixture):
    """Verify user cannot checkout unknown plan."""
    client, _ = billing_fixture
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "bill2@example.com", "password": "StrongPassword123!"},
    )
    token = reg.json()["access_token"]

    res = await client.post(
        "/api/v1/billing/checkout",
        json={"plan_name": "ultra_vip_super"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 404


@pytest.mark.asyncio
async def test_checkout_session_success(billing_fixture):
    """Verify successful creation of Stripe checkout session."""
    client, _ = billing_fixture
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "bill3@example.com", "password": "StrongPassword123!"},
    )
    token = reg.json()["access_token"]

    res = await client.post(
        "/api/v1/billing/checkout",
        json={"plan_name": "personal"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 201
    data = res.json()
    assert "checkout_url" in data
    assert "session_id" in data
    assert "cs_test_" in data["session_id"]


@pytest.mark.asyncio
async def test_portal_session_requires_customer_id(billing_fixture):
    """Verify portal cannot be opened if user has no customer ID."""
    client, _ = billing_fixture
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "bill4@example.com", "password": "StrongPassword123!"},
    )
    token = reg.json()["access_token"]

    res = await client.post(
        "/api/v1/billing/portal",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 400
    assert "No billing customer associated" in res.json()["detail"]


@pytest.mark.asyncio
async def test_webhook_invalid_signature_rejected(billing_fixture):
    """Verify webhook rejects requests with invalid signature."""
    client, _ = billing_fixture
    with patch("stripe.Webhook.construct_event", side_effect=stripe.SignatureVerificationError("Invalid sig", "sig")):
        with patch("billing.stripe_client.settings.stripe_webhook_secret", "whsec_test"):
            res = await client.post(
                "/api/v1/billing/webhook",
                content=b'{"type": "checkout.session.completed"}',
                headers={"Stripe-Signature": "invalid_sig"},
            )
            assert res.status_code == 400


@pytest.mark.asyncio
async def test_webhook_checkout_completed_upgrades_user(billing_fixture):
    """Verify checkout.session.completed event upgrades user plan and creates subscription."""
    client, session_factory = billing_fixture
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "upgradee@example.com", "password": "StrongPassword123!"},
    )
    user_id = reg.json()["user"]["id"]

    # Post Stripe webhook event
    event_payload = {
        "id": "evt_test_123",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": "cs_test_abc",
                "client_reference_id": user_id,
                "customer": "cus_stripe_123",
                "subscription": "sub_stripe_abc",
                "metadata": {
                    "user_id": user_id,
                    "plan_name": "plus",
                },
            }
        },
    }

    res = await client.post(
        "/api/v1/billing/webhook",
        content=json.dumps(event_payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    assert res.status_code == 200

    # Verify user in database is now plus
    async with session_factory() as db:
        user_res = await db.execute(select(User).where(User.email == "upgradee@example.com"))
        user = user_res.scalar_one()
        assert user.plan.name == "plus"
        assert user.stripe_customer_id == "cus_stripe_123"

        # Verify subscription record
        sub_res = await db.execute(select(Subscription).where(Subscription.user_id == user.id))
        sub = sub_res.scalar_one()
        assert sub.status == "active"
        assert sub.provider_subscription_id == "sub_stripe_abc"
        assert sub.payment_provider == "stripe"

        # Verify audit log
        audit_res = await db.execute(
            select(AuditLog).where(AuditLog.actor_user_id == user.id, AuditLog.action == "subscription_activated")
        )
        audit = audit_res.scalar_one()
        assert audit.event_metadata["plan_name"] == "plus"


@pytest.mark.asyncio
async def test_webhook_subscription_deleted_downgrades_to_free(billing_fixture):
    """Verify customer.subscription.deleted downgrades user back to free."""
    client, session_factory = billing_fixture
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "downgradee@example.com", "password": "StrongPassword123!"},
    )
    user_id = reg.json()["user"]["id"]

    # 1. First upgrade to personal
    upgrade_event = {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "client_reference_id": user_id,
                "customer": "cus_stripe_456",
                "subscription": "sub_stripe_xyz",
                "metadata": {"user_id": user_id, "plan_name": "personal"},
            }
        },
    }
    await client.post("/api/v1/billing/webhook", content=json.dumps(upgrade_event).encode("utf-8"))

    # Verify upgraded
    async with session_factory() as db:
        user_res = await db.execute(select(User).where(User.email == "downgradee@example.com"))
        user = user_res.scalar_one()
        assert user.plan.name == "personal"

    # 2. Receive subscription deletion webhook
    delete_event = {
        "type": "customer.subscription.deleted",
        "data": {
            "object": {
                "id": "sub_stripe_xyz",
            }
        },
    }
    del_res = await client.post("/api/v1/billing/webhook", content=json.dumps(delete_event).encode("utf-8"))
    assert del_res.status_code == 200

    # Verify downgraded back to free
    async with session_factory() as db:
        user_res = await db.execute(select(User).where(User.email == "downgradee@example.com"))
        user = user_res.scalar_one()
        assert user.plan.name == "free"

        sub_res = await db.execute(select(Subscription).where(Subscription.user_id == user.id))
        sub = sub_res.scalar_one()
        assert sub.status == "cancelled"
