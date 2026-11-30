"""
Dedicated tests for the Pro Developer CI/CD long-polling `waitForEmail` endpoint:
  GET /api/v1/inboxes/{inbox_id}/messages/wait
"""
from __future__ import annotations

import asyncio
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
from models import Inbox, Message, Plan, User

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def wait_env():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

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
                    max_storage_bytes=data["max_storage_bytes"],
                    max_custom_domains=data["max_custom_domains"],
                    max_team_seats=data["max_team_seats"],
                    api_access=data["api_access"],
                    api_rate_limit_per_min=data["api_rate_limit_per_min"],
                    webhook_access=data["webhook_access"],
                    custom_domain_access=data["custom_domain_access"],
                    price_inr_monthly=data["price_inr_monthly"],
                    otp_extraction_tier=data["otp_extraction_tier"],
                    auth_signals_tier=data["auth_signals_tier"],
                    audit_logs_retention_days=data["audit_logs_retention_days"],
                    secure_sharing_configurable=data["secure_sharing_configurable"],
                    priority_support=data["priority_support"],
                    is_active=True,
                )
            )
        await db.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, session_factory

    app.dependency_overrides.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


async def _seed_user_and_inbox(session_factory, plan_name: str):
    async with session_factory() as db:
        plan = (await db.execute(select(Plan).where(Plan.name == plan_name))).scalar_one()
        user = User(
            id=uuid.uuid4(),
            email=f"wait_{plan_name}_{uuid.uuid4().hex[:6]}@example.com",
            password_hash=hash_password("Password12345!"),
            is_active=True,
            is_verified=True,
            plan_id=plan.id,
        )
        db.add(user)
        await db.flush()

        inbox = Inbox(
            id=uuid.uuid4(),
            address=f"wait_{uuid.uuid4().hex[:8]}@tempmail.dev",
            user_id=user.id,
            access_token_hash="fakehash",
            plan_type=plan_name,
            expires_at=datetime.now(UTC) + timedelta(days=30),
        )
        db.add(inbox)
        await db.commit()
        return user.id, user.email, inbox.id


@pytest.mark.asyncio
async def test_wait_for_email_pro_immediate_and_x_api_key(wait_env):
    """Pro inbox owner can wait via JWT or X-API-Key and filter by subject/sender/otp_only."""
    client, session_factory = wait_env
    user_id, email, inbox_id = await _seed_user_and_inbox(session_factory, "pro")
    jwt_headers = {"Authorization": f"Bearer {create_access_token(user_id, email)}"}

    key_resp = await client.post("/api/v1/api-keys", json={"name": "CI Key"}, headers=jwt_headers)
    assert key_resp.status_code == 201
    raw_key = key_resp.json()["raw_key"]

    # Insert one non-matching promotional message and one matching OTP message
    async with session_factory() as db:
        db.add_all([
            Message(
                id=uuid.uuid4(),
                inbox_id=inbox_id,
                from_address="newsletter@promo.example",
                subject="Weekly Digest",
                received_at=datetime.now(UTC) - timedelta(seconds=5),
                expires_at=datetime.now(UTC) + timedelta(days=30),
                otp_detected=False,
            ),
            Message(
                id=uuid.uuid4(),
                inbox_id=inbox_id,
                from_address="security@acme-auth.com",
                subject="Your Acme Login Code",
                received_at=datetime.now(UTC),
                expires_at=datetime.now(UTC) + timedelta(days=30),
                otp_detected=True,
                otp_code="654321",
            ),
        ])
        await db.commit()

    res = await client.get(
        f"/api/v1/inboxes/{inbox_id}/messages/wait",
        params={"otp_only": "true", "subject": "Acme Login", "sender": "acme-auth.com", "timeout_seconds": 1.5},
        headers={"X-API-Key": raw_key},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["otp_code"] == "654321"
    assert body["from_address"] == "security@acme-auth.com"


@pytest.mark.asyncio
async def test_wait_for_email_async_arrival(wait_env):
    """waitForEmail resolves as soon as a matching message is persisted during long-poll."""
    client, session_factory = wait_env
    user_id, email, inbox_id = await _seed_user_and_inbox(session_factory, "pro")
    jwt_headers = {"Authorization": f"Bearer {create_access_token(user_id, email)}"}

    async def insert_delayed_message():
        await asyncio.sleep(0.2)
        async with session_factory() as db:
            db.add(
                Message(
                    id=uuid.uuid4(),
                    inbox_id=inbox_id,
                    from_address="ci@gitlab.example",
                    subject="Pipeline Reset Token",
                    received_at=datetime.now(UTC),
                    expires_at=datetime.now(UTC) + timedelta(days=30),
                    otp_detected=True,
                    otp_code="998877",
                )
            )
            await db.commit()

    producer = asyncio.create_task(insert_delayed_message())
    try:
        res = await client.get(
            f"/api/v1/inboxes/{inbox_id}/messages/wait",
            params={"subject": "Pipeline Reset", "timeout_seconds": 3.0},
            headers=jwt_headers,
        )
    finally:
        await producer

    assert res.status_code == 200
    assert res.json()["otp_code"] == "998877"


@pytest.mark.asyncio
async def test_wait_for_email_timeout_returns_408(wait_env):
    """waitForEmail returns HTTP 408 when no matching email arrives before timeout."""
    client, session_factory = wait_env
    user_id, email, inbox_id = await _seed_user_and_inbox(session_factory, "pro")
    jwt_headers = {"Authorization": f"Bearer {create_access_token(user_id, email)}"}

    res = await client.get(
        f"/api/v1/inboxes/{inbox_id}/messages/wait",
        params={"subject": "Never Arrives", "timeout_seconds": 0.5},
        headers=jwt_headers,
    )
    assert res.status_code == 408


@pytest.mark.asyncio
async def test_wait_for_email_blocked_for_non_pro_accounts(wait_env):
    """Personal and Plus Family owners receive 403 Forbidden on the Pro CI waitForEmail endpoint."""
    client, session_factory = wait_env

    for plan_name in ("personal", "plus"):
        user_id, email, inbox_id = await _seed_user_and_inbox(session_factory, plan_name)
        headers = {"Authorization": f"Bearer {create_access_token(user_id, email)}"}
        res = await client.get(
            f"/api/v1/inboxes/{inbox_id}/messages/wait",
            params={"timeout_seconds": 0.5},
            headers=headers,
        )
        assert res.status_code == 403, f"Expected 403 for {plan_name}, got {res.status_code}"
