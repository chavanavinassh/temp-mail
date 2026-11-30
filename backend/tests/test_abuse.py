"""
Tests for abuse reporting, 1-hour threshold auto-suspension, and suspended inbox access blocking.
"""
from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from database import Base, get_db
from main import app
from models import Inbox, SecurityEvent

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def test_client():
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
async def test_report_abuse_success(test_client):
    ac, session_factory = test_client

    # Create an active inbox
    raw_token = "secrettoken123"
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    inbox_id = uuid.uuid4()

    async with session_factory() as session:
        inbox = Inbox(
            id=inbox_id,
            address="abuse-target@mail.example.com",
            access_token_hash=token_hash,
            plan_type="free",
            status="active",
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        session.add(inbox)
        await session.commit()

    # Submit abuse report
    res = await ac.post(
        "/api/v1/abuse/report",
        json={
            "inbox_id": str(inbox_id),
            "report_type": "phishing",
            "description": "Suspicious login form phishing test",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["reported_inbox_id"] == str(inbox_id)
    assert data["report_type"] == "phishing"
    assert data["status"] == "open"


@pytest.mark.asyncio
async def test_report_abuse_nonexistent_inbox(test_client):
    ac, _ = test_client
    fake_id = str(uuid.uuid4())

    res = await ac.post(
        "/api/v1/abuse/report",
        json={
            "inbox_id": fake_id,
            "report_type": "spam",
        },
    )
    assert res.status_code == 404


@pytest.mark.asyncio
async def test_auto_suspension_on_three_reports(test_client):
    """Submitting 3 reports within 1 hour automatically suspends the inbox."""
    ac, session_factory = test_client

    raw_token = "inboxtoken456"
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    inbox_id = uuid.uuid4()

    async with session_factory() as session:
        inbox = Inbox(
            id=inbox_id,
            address="target-suspend@mail.example.com",
            access_token_hash=token_hash,
            plan_type="free",
            status="active",
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        session.add(inbox)
        await session.commit()

    # Report 1
    r1 = await ac.post(
        "/api/v1/abuse/report",
        json={"inbox_id": str(inbox_id), "report_type": "spam", "description": "Spam 1"},
    )
    assert r1.status_code == 201

    # Check status: still active
    async with session_factory() as session:
        ib = (await session.execute(select(Inbox).where(Inbox.id == inbox_id))).scalar_one()
        assert ib.status == "active"

    # Report 2
    r2 = await ac.post(
        "/api/v1/abuse/report",
        json={"inbox_id": str(inbox_id), "report_type": "phishing", "description": "Phish 2"},
    )
    assert r2.status_code == 201

    async with session_factory() as session:
        ib = (await session.execute(select(Inbox).where(Inbox.id == inbox_id))).scalar_one()
        assert ib.status == "active"

    # Report 3 -> triggers auto-suspension!
    r3 = await ac.post(
        "/api/v1/abuse/report",
        json={"inbox_id": str(inbox_id), "report_type": "malware", "description": "Malware 3"},
    )
    assert r3.status_code == 201

    # Verify inbox is now suspended
    async with session_factory() as session:
        ib = (await session.execute(select(Inbox).where(Inbox.id == inbox_id))).scalar_one()
        assert ib.status == "suspended"

        # Verify SecurityEvent was logged
        sec_res = await session.execute(
            select(SecurityEvent).where(SecurityEvent.event_type == "inbox_auto_suspended")
        )
        sec = sec_res.scalar_one_or_none()
        assert sec is not None
        assert sec.severity == "high"
        assert sec.details["reports_count"] == 3

    # Now verify that attempting to access the suspended inbox returns 403 Forbidden
    access_res = await ac.get(
        f"/api/v1/inboxes/{inbox_id}",
        headers={"Authorization": f"Bearer {raw_token}"},
    )
    assert access_res.status_code == 403
    assert "suspended" in access_res.json()["detail"].lower()
