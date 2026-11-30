"""
Tests for message listing with search and sender filtering.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from database import Base, get_db
from main import app
from models import Inbox, Message

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def search_test_env():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    inbox_id = uuid.uuid4()
    raw_token = "search-test-token"
    from routers.inboxes import _hash_token

    async with session_factory() as db:
        inbox = Inbox(
            id=inbox_id,
            address="searchbox@mail.example.com",
            access_token_hash=_hash_token(raw_token),
            status="active",
            region="in-1",
            expires_at=datetime.now(UTC) + timedelta(minutes=10),
        )
        db.add(inbox)

        # Seed 3 messages
        m1 = Message(
            id=uuid.uuid4(),
            inbox_id=inbox_id,
            from_address="security@github.com",
            subject="Your GitHub verification code",
            received_at=datetime.now(UTC) - timedelta(minutes=3),
            otp_detected=True,
            expires_at=inbox.expires_at,
        )
        m2 = Message(
            id=uuid.uuid4(),
            inbox_id=inbox_id,
            from_address="newsletter@techcrunch.com",
            subject="Weekly AI Roundup",
            received_at=datetime.now(UTC) - timedelta(minutes=2),
            otp_detected=False,
            expires_at=inbox.expires_at,
        )
        m3 = Message(
            id=uuid.uuid4(),
            inbox_id=inbox_id,
            from_address="billing@stripe.com",
            subject="Invoice for November 2026",
            received_at=datetime.now(UTC) - timedelta(minutes=1),
            otp_detected=False,
            expires_at=inbox.expires_at,
        )
        db.add_all([m1, m2, m3])
        await db.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac, inbox_id, raw_token

    app.dependency_overrides.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


class TestMessageSearchAndFilter:
    async def test_search_by_subject(self, search_test_env):
        client, inbox_id, token = search_test_env
        res = await client.get(
            f"/api/v1/inboxes/{inbox_id}/messages?search=GitHub",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 200
        msgs = res.json()
        assert len(msgs) == 1
        assert "GitHub" in msgs[0]["subject"]

    async def test_filter_by_sender(self, search_test_env):
        client, inbox_id, token = search_test_env
        res = await client.get(
            f"/api/v1/inboxes/{inbox_id}/messages?sender=stripe.com",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 200
        msgs = res.json()
        assert len(msgs) == 1
        assert "stripe.com" in msgs[0]["from_address"]

    async def test_filter_by_otp_only(self, search_test_env):
        client, inbox_id, token = search_test_env
        res = await client.get(
            f"/api/v1/inboxes/{inbox_id}/messages?otp_only=true",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 200
        msgs = res.json()
        assert len(msgs) == 1
        assert msgs[0]["otp_detected"] is True
