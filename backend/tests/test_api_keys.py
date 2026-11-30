"""
Tests for API Key generation, management, and authentication.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from auth.security import create_access_token
from database import Base, get_db
from main import app
from models import ApiKey, Plan, User

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def api_keys_fixture():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    # Seed plans
    async with session_factory() as db:
        plans = [
            Plan(
                name="free",
                display_name="Free",
                max_inboxes=1,
                api_access=False,
                webhook_access=False,
                custom_domain_access=False,
            ),
            Plan(
                name="personal",
                display_name="Personal Plan",
                max_inboxes=10,
                api_access=False,
                webhook_access=False,
                custom_domain_access=False,
            ),
            Plan(
                name="plus",
                display_name="Plus Family Plan",
                max_inboxes=25,
                api_access=False,
                webhook_access=False,
                custom_domain_access=True,
                max_custom_domains=2,
            ),
            Plan(
                name="pro",
                display_name="Pro Developer Plan",
                max_inboxes=100,
                api_access=True,
                webhook_access=True,
                custom_domain_access=True,
                max_custom_domains=-1,
            ),
        ]
        db.add_all(plans)
        await db.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac, session_factory

    app.dependency_overrides.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.mark.asyncio
async def test_create_api_key_plan_denied(api_keys_fixture):
    """Free tier user cannot generate API keys (403 Forbidden)."""
    client, session_factory = api_keys_fixture

    async with session_factory() as db:
        free_plan = (await db.execute(select(Plan).where(Plan.name == "free"))).scalar_one()
        user = User(
            email="free_dev@example.com",
            is_active=True,
            is_verified=True,
            plan_id=free_plan.id,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        user_id = user.id
        user_email = user.email

    token = create_access_token(user_id, user_email)
    headers = {"Authorization": f"Bearer {token}"}

    resp = await client.post(
        "/api/v1/api-keys",
        json={"name": "Test Key"},
        headers=headers,
    )
    assert resp.status_code == 403
    assert "API access is not enabled" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_create_and_list_api_keys(api_keys_fixture):
    """Pro tier user can create API keys and view key list without raw tokens."""
    client, session_factory = api_keys_fixture

    async with session_factory() as db:
        pro_plan = (await db.execute(select(Plan).where(Plan.name == "pro"))).scalar_one()
        user = User(
            email="basic_dev@example.com",
            is_active=True,
            is_verified=True,
            plan_id=pro_plan.id,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        user_id = user.id
        user_email = user.email

    token = create_access_token(user_id, user_email)
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Create key
    resp = await client.post(
        "/api/v1/api-keys",
        json={"name": "CI Runner Key"},
        headers=headers,
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "CI Runner Key"
    assert "raw_key" in data
    raw_key = data["raw_key"]
    assert raw_key.startswith("tm_live_")
    assert len(raw_key) == 72
    assert data["key_prefix"] == raw_key[:12]

    # 2. List keys — raw_key must not be returned in list
    list_resp = await client.get("/api/v1/api-keys", headers=headers)
    assert list_resp.status_code == 200
    keys_list = list_resp.json()
    assert len(keys_list) == 1
    assert keys_list[0]["name"] == "CI Runner Key"
    assert "raw_key" not in keys_list[0]
    assert keys_list[0]["key_prefix"] == raw_key[:12]


@pytest.mark.asyncio
async def test_authenticate_via_x_api_key_header(api_keys_fixture):
    """Calling user endpoints with X-API-Key authenticates and updates last_used_at."""
    client, session_factory = api_keys_fixture

    async with session_factory() as db:
        pro_plan = (await db.execute(select(Plan).where(Plan.name == "pro"))).scalar_one()
        user = User(
            email="api_auth@example.com",
            is_active=True,
            is_verified=True,
            plan_id=pro_plan.id,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        user_id = user.id
        user_email = user.email

    jwt_token = create_access_token(user_id, user_email)

    # Create API key
    create_resp = await client.post(
        "/api/v1/api-keys",
        json={"name": "SDK Key"},
        headers={"Authorization": f"Bearer {jwt_token}"},
    )
    raw_key = create_resp.json()["raw_key"]

    # Call GET /users/me using X-API-Key
    me_resp = await client.get("/api/v1/users/me", headers={"X-API-Key": raw_key})
    assert me_resp.status_code == 200
    me_data = me_resp.json()
    assert me_data["email"] == "api_auth@example.com"

    # Call GET /users/me using Authorization: Bearer <raw_api_key>
    bearer_resp = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {raw_key}"})
    assert bearer_resp.status_code == 200
    assert bearer_resp.json()["email"] == "api_auth@example.com"

    # Verify last_used_at was updated in db
    async with session_factory() as db:
        db_key = (await db.execute(select(ApiKey).where(ApiKey.name == "SDK Key"))).scalar_one()
        assert db_key.last_used_at is not None


@pytest.mark.asyncio
async def test_revoke_api_key(api_keys_fixture):
    """Revoked API key cannot authenticate."""
    client, session_factory = api_keys_fixture

    async with session_factory() as db:
        pro_plan = (await db.execute(select(Plan).where(Plan.name == "pro"))).scalar_one()
        user = User(
            email="revoke_test@example.com",
            is_active=True,
            is_verified=True,
            plan_id=pro_plan.id,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        user_id = user.id
        user_email = user.email

    jwt_token = create_access_token(user_id, user_email)

    create_resp = await client.post(
        "/api/v1/api-keys",
        json={"name": "Temporary Key"},
        headers={"Authorization": f"Bearer {jwt_token}"},
    )
    key_id = create_resp.json()["id"]
    raw_key = create_resp.json()["raw_key"]

    # Revoke key
    del_resp = await client.delete(f"/api/v1/api-keys/{key_id}", headers={"Authorization": f"Bearer {jwt_token}"})
    assert del_resp.status_code == 204

    # Attempt to use revoked key
    auth_resp = await client.get("/api/v1/users/me", headers={"X-API-Key": raw_key})
    assert auth_resp.status_code == 401


@pytest.mark.asyncio
async def test_expired_api_key_rejected(api_keys_fixture):
    """Expired API key returns 401."""
    client, session_factory = api_keys_fixture

    async with session_factory() as db:
        pro_plan = (await db.execute(select(Plan).where(Plan.name == "pro"))).scalar_one()
        user = User(
            email="expired_key@example.com",
            is_active=True,
            is_verified=True,
            plan_id=pro_plan.id,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        user_id = user.id
        user_email = user.email

    jwt_token = create_access_token(user_id, user_email)

    # Set expires_at in the past
    past_date = (datetime.now(UTC) - timedelta(hours=1)).isoformat()

    create_resp = await client.post(
        "/api/v1/api-keys",
        json={"name": "Expired Key", "expires_at": past_date},
        headers={"Authorization": f"Bearer {jwt_token}"},
    )
    raw_key = create_resp.json()["raw_key"]

    # Attempt to use expired key
    auth_resp = await client.get("/api/v1/users/me", headers={"X-API-Key": raw_key})
    assert auth_resp.status_code == 401
    assert "expired" in auth_resp.json()["detail"].lower()
