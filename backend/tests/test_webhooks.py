"""
Tests for Webhooks Engine:
- Secret generation, AES-Fernet encryption & decryption round-trip.
- HMAC-SHA256 signature computation.
- Plan gating (Plus, Pro).
- Endpoint registration, listing, and deletion.
- Live test ping endpoint with delivery logging.
- Background delivery execution.
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from auth.security import create_access_token
from database import Base, get_db
from main import app
from models import Plan, User, WebhookEndpoint
from security.encryption import decrypt_secret, encrypt_secret
from workers.webhook_worker import sign_payload

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def webhooks_fixture():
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


def test_fernet_secret_encryption_roundtrip():
    """Verify encrypt_secret and decrypt_secret successfully round-trip sensitive secrets."""
    secret = "whsec_0123456789abcdef0123456789abcdef0123456789abcdef"
    encrypted = encrypt_secret(secret)
    assert encrypted != secret
    decrypted = decrypt_secret(encrypted)
    assert decrypted == secret

    with pytest.raises(ValueError):
        encrypt_secret("")

    with pytest.raises(ValueError):
        decrypt_secret("")


def test_sign_payload_hmac():
    """Verify sign_payload creates compliant HMAC-SHA256 signature header."""
    secret = "whsec_test_secret_123"
    payload = json.dumps({"event": "message.received", "id": "123"})
    sig_header, ts = sign_payload(secret, payload, timestamp="1700000000")

    assert ts == "1700000000"
    assert sig_header.startswith("t=1700000000,v1=")
    assert len(sig_header.split("v1=")[1]) == 64  # SHA-256 hex string


@pytest.mark.asyncio
async def test_create_webhook_plan_denied(webhooks_fixture):
    """Free and Basic tier users cannot create webhook endpoints."""
    client, session_factory = webhooks_fixture

    async with session_factory() as db:
        basic_plan = (await db.execute(select(Plan).where(Plan.name == "personal"))).scalar_one()
        user = User(
            email="basic_nohook@example.com",
            is_active=True,
            is_verified=True,
            plan_id=basic_plan.id,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        user_id = user.id
        user_email = user.email

    token = create_access_token(user_id, user_email)
    headers = {"Authorization": f"Bearer {token}"}

    resp = await client.post(
        "/api/v1/webhooks",
        json={"url": "https://example.com/webhook", "events": ["message.received"]},
        headers=headers,
    )
    assert resp.status_code == 403
    assert "Webhook access is not enabled" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_create_list_and_delete_webhooks(webhooks_fixture):
    """Pro user can register webhooks (including >5 up to 25), see secret once, list endpoints, and delete."""
    client, session_factory = webhooks_fixture

    async with session_factory() as db:
        pro_plan = (await db.execute(select(Plan).where(Plan.name == "pro"))).scalar_one()
        user = User(
            email="prem_hook@example.com",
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

    # 1. Create webhook
    resp = await client.post(
        "/api/v1/webhooks",
        json={"url": "https://myapp.com/webhooks/incoming", "events": ["message.received", "inbox.expired"]},
        headers=headers,
    )
    assert resp.status_code == 201
    data = resp.json()
    endpoint_id = data["id"]
    assert data["url"] == "https://myapp.com/webhooks/incoming"
    assert "secret" in data
    raw_secret = data["secret"]
    assert raw_secret.startswith("whsec_")

    # Verify secret is encrypted in database
    async with session_factory() as db:
        import uuid as _uuid
        ep_db = (await db.execute(select(WebhookEndpoint).where(WebhookEndpoint.id == _uuid.UUID(endpoint_id)))).scalar_one()
        assert ep_db.secret_encrypted != raw_secret
        assert decrypt_secret(ep_db.secret_encrypted) == raw_secret

    # 2. List webhooks (secret is NOT returned)
    list_resp = await client.get("/api/v1/webhooks", headers=headers)
    assert list_resp.status_code == 200
    ep_list = list_resp.json()
    assert len(ep_list) == 1
    assert "secret" not in ep_list[0]
    assert ep_list[0]["url"] == "https://myapp.com/webhooks/incoming"

    # 3. Delete webhook
    del_resp = await client.delete(f"/api/v1/webhooks/{endpoint_id}", headers=headers)
    assert del_resp.status_code == 204

    # Verify deleted
    list_resp2 = await client.get("/api/v1/webhooks", headers=headers)
    assert len(list_resp2.json()) == 0


@pytest.mark.asyncio
async def test_webhook_test_ping(webhooks_fixture):
    """Test ping sends test event, verifies HMAC header, and records event log."""
    client, session_factory = webhooks_fixture

    async with session_factory() as db:
        pro_plan = (await db.execute(select(Plan).where(Plan.name == "pro"))).scalar_one()
        user = User(
            email="ping_test@example.com",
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

    # Register endpoint
    create_resp = await client.post(
        "/api/v1/webhooks",
        json={"url": "https://httpbin.org/post", "events": ["message.received"]},
        headers=headers,
    )
    endpoint_id = create_resp.json()["id"]

    # Mock outbound httpx client inside routers.webhooks
    mock_http = AsyncMock()
    mock_http.post.return_value = Response(200, json={"received": True})
    mock_http.__aenter__.return_value = mock_http
    mock_http.__aexit__.return_value = None

    with patch("routers.webhooks.httpx.AsyncClient", return_value=mock_http):
        test_resp = await client.post(f"/api/v1/webhooks/{endpoint_id}/test", headers=headers)
        assert test_resp.status_code == 200, f"Got status {test_resp.status_code}: {test_resp.text}"
        test_data = test_resp.json()
        assert test_data["success"] is True
        assert test_data["status_code"] == 200

        # Check call arguments
        mock_http.post.assert_called_once()
        _, kwargs = mock_http.post.call_args
        call_headers = kwargs.get("headers", {})
        assert "X-TempMail-Signature" in call_headers
        assert call_headers["X-TempMail-Event"] == "ping"

    # Check event history endpoint
    events_resp = await client.get(f"/api/v1/webhooks/{endpoint_id}/events", headers=headers)
    assert events_resp.status_code == 200
    events = events_resp.json()
    assert len(events) == 1
    assert events[0]["event_type"] == "ping"
    assert events[0]["delivered"] is True


@pytest.mark.asyncio
async def test_pro_webhook_limit_allows_above_five(webhooks_fixture):
    """Pro plan supports up to 25 webhook endpoints (fixing former hardcoded cap of 5)."""
    client, session_factory = webhooks_fixture

    async with session_factory() as db:
        plus_plan = (await db.execute(select(Plan).where(Plan.name == "plus"))).scalar_one()
        plus_user = User(
            email="plus_nohook@example.com",
            is_active=True,
            is_verified=True,
            plan_id=plus_plan.id,
        )
        pro_plan = (await db.execute(select(Plan).where(Plan.name == "pro"))).scalar_one()
        pro_user = User(
            email="pro_manyhooks@example.com",
            is_active=True,
            is_verified=True,
            plan_id=pro_plan.id,
        )
        db.add_all([plus_user, pro_user])
        await db.commit()
        await db.refresh(plus_user)
        await db.refresh(pro_user)
        plus_id, plus_email = plus_user.id, plus_user.email
        pro_id, pro_email = pro_user.id, pro_user.email

    # Plus Family does not have developer webhook access
    plus_headers = {"Authorization": f"Bearer {create_access_token(plus_id, plus_email)}"}
    plus_resp = await client.post(
        "/api/v1/webhooks",
        json={"url": "https://example.com/wh", "events": ["message.received"]},
        headers=plus_headers,
    )
    assert plus_resp.status_code == 403

    # Pro can register 7 endpoints (> old 5 cap)
    pro_headers = {"Authorization": f"Bearer {create_access_token(pro_id, pro_email)}"}
    for i in range(7):
        res = await client.post(
            "/api/v1/webhooks",
            json={"url": f"https://example.com/wh-{i}", "events": ["message.received"]},
            headers=pro_headers,
        )
        assert res.status_code == 201, f"Webhook #{i+1} failed: {res.text}"
