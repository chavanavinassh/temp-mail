"""
Tests for SMTP recipient validation and open-relay prevention.
Verifies:
1. Recipient validation endpoint rejects unknown recipients
2. Recipient validation endpoint rejects expired inboxes
3. Recipient validation endpoint accepts valid, active recipients
4. Postfix policy script parsing logic responds with REJECT when invalid
"""
from __future__ import annotations

import io
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from database import Base, get_db
from main import app
from models import Inbox
from smtp.recipient_validator import main as policy_main

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture
async def test_env():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    # Seed data
    active_address = "valid_recipient@mail.example.com"
    expired_address = "expired_recipient@mail.example.com"

    async with session_factory() as session:
        active_inbox = Inbox(
            id=uuid.uuid4(),
            address=active_address,
            access_token_hash="hash1",
            plan_type="free",
            status="active",
            region="in-1",
            expires_at=datetime.now(UTC) + timedelta(minutes=10),
        )
        expired_inbox = Inbox(
            id=uuid.uuid4(),
            address=expired_address,
            access_token_hash="hash2",
            plan_type="free",
            status="expired",
            region="in-1",
            expires_at=datetime.now(UTC) - timedelta(minutes=5),
        )
        session.add_all([active_inbox, expired_inbox])
        await session.commit()

    yield {
        "active_address": active_address,
        "expired_address": expired_address,
    }

    app.dependency_overrides.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.mark.asyncio
async def test_recipient_validation_active_address(test_env):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        resp = await ac.post(
            "/internal/validate-recipient",
            json={"address": test_env["active_address"]},
        )
        assert resp.status_code == 200
        assert resp.json()["valid"] is True


@pytest.mark.asyncio
async def test_recipient_validation_expired_address(test_env):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        resp = await ac.post(
            "/internal/validate-recipient",
            json={"address": test_env["expired_address"]},
        )
        assert resp.status_code == 200
        assert resp.json()["valid"] is False


@pytest.mark.asyncio
async def test_recipient_validation_unknown_address(test_env):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        resp = await ac.post(
            "/internal/validate-recipient",
            json={"address": "doesnotexist@mail.example.com"},
        )
        assert resp.status_code == 200
        assert resp.json()["valid"] is False


def test_postfix_policy_protocol_rejection():
    """Verify Postfix policy daemon returns REJECT for an unknown recipient."""
    simulated_input = (
        "request=smtpd_access_policy\n"
        "protocol_state=RCPT\n"
        "recipient=attacker_target@externaldomain.com\n"
        "\n"
    )
    with patch("sys.stdin", io.StringIO(simulated_input)), \
         patch("sys.stdout", new_callable=io.StringIO) as mock_stdout, \
         patch("smtp.recipient_validator.validate", return_value=False):
        policy_main()
        output = mock_stdout.getvalue()
        assert "action=REJECT Unknown recipient" in output


def test_postfix_policy_protocol_acceptance():
    """Verify Postfix policy daemon returns dunno (accept) for a valid recipient."""
    simulated_input = (
        "request=smtpd_access_policy\n"
        "protocol_state=RCPT\n"
        "recipient=user123@mail.example.com\n"
        "\n"
    )
    with patch("sys.stdin", io.StringIO(simulated_input)), \
         patch("sys.stdout", new_callable=io.StringIO) as mock_stdout, \
         patch("smtp.recipient_validator.validate", return_value=True):
        policy_main()
        output = mock_stdout.getvalue()
        assert "action=dunno" in output


@pytest.mark.asyncio
async def test_internal_deliver_email_enqueues_task(test_env):
    with patch("workers.email_processor.process_incoming_email.delay") as mock_delay:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            resp = await ac.post(
                "/internal/deliver-email",
                json={"raw_b64": "U3ViamVjdDogSGVsbG8K", "recipient": test_env["active_address"]},
            )
            assert resp.status_code == 202
            assert resp.json() == {"queued": True, "recipient": test_env["active_address"]}
            mock_delay.assert_called_once_with("U3ViamVjdDogSGVsbG8K", test_env["active_address"])


@pytest.mark.asyncio
async def test_internal_deliver_email_rejects_missing_payload(test_env):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        resp = await ac.post(
            "/internal/deliver-email",
            json={"raw_b64": "", "recipient": ""},
        )
        assert resp.status_code == 400
        assert resp.json()["queued"] is False
