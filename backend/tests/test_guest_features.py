"""
Tests for guest / free user features:
- POST /api/v1/inboxes/{id}/extend (+10 min timer extend)
- DELETE /api/v1/messages/{id} (single message deletion)
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from database import Base, get_db
from main import app
from models import Message

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture(scope="function")
async def test_db():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    yield session_factory
    app.dependency_overrides.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture
async def client(test_db):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac


class TestGuestTimerExtend:
    async def test_extend_inbox_success(self, client: AsyncClient):
        # Create inbox
        res = await client.post("/api/v1/inboxes")
        assert res.status_code == 201
        inbox_data = res.json()
        inbox_id = inbox_data["id"]
        token = inbox_data["access_token"]
        orig_expires = datetime.fromisoformat(inbox_data["expires_at"].replace("Z", "+00:00"))

        # Extend timer
        extend_res = await client.post(
            f"/api/v1/inboxes/{inbox_id}/extend",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert extend_res.status_code == 200
        extended_data = extend_res.json()
        new_expires = datetime.fromisoformat(extended_data["expires_at"].replace("Z", "+00:00"))

        # Should be roughly 10 minutes further out than original
        assert new_expires > orig_expires
        diff_seconds = (new_expires - orig_expires).total_seconds()
        assert 590 <= diff_seconds <= 610

    async def test_extend_inbox_requires_token(self, client: AsyncClient):
        res = await client.post("/api/v1/inboxes")
        inbox_id = res.json()["id"]

        extend_res = await client.post(f"/api/v1/inboxes/{inbox_id}/extend")
        assert extend_res.status_code == 401

    async def test_extend_inbox_invalid_token_returns_403(self, client: AsyncClient):
        res = await client.post("/api/v1/inboxes")
        inbox_id = res.json()["id"]

        extend_res = await client.post(
            f"/api/v1/inboxes/{inbox_id}/extend",
            headers={"Authorization": "Bearer badtoken123"},
        )
        assert extend_res.status_code == 403

    async def test_extend_user_inbox_paid_tiers(self, client: AsyncClient, test_db):
        # 1. Register a user
        reg_res = await client.post(
            "/api/v1/auth/register",
            json={"email": "paiduser@example.com", "password": "Password12345!"},
        )
        assert reg_res.status_code == 201
        token = reg_res.json()["access_token"]

        # 2. Upgrade user to Plus plan in DB
        from models import Plan, User
        from sqlalchemy import select
        async with test_db() as session:
            user_res = await session.execute(select(User).where(User.email == "paiduser@example.com"))
            user = user_res.scalar_one()
            prem_res = await session.execute(select(Plan).where(Plan.name == "plus"))
            prem_plan = prem_res.scalar_one_or_none()
            if not prem_plan:
                prem_plan = Plan(name="plus", display_name="Plus Plan", max_inboxes=25, retention_seconds=2592000)
                session.add(prem_plan)
                await session.flush()
            user.plan_id = prem_plan.id
            await session.commit()

        # 3. Create a private user inbox
        inbox_res = await client.post(
            "/api/v1/users/me/inboxes",
            json={"custom_label": "Work Inbound"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert inbox_res.status_code == 201
        inbox_id = inbox_res.json()["id"]

        # Simulate inbox nearing expiry (1 day remaining)
        from models import Inbox
        tomorrow = datetime.now(UTC) + timedelta(days=1)
        async with test_db() as session:
            ib_obj = await session.get(Inbox, uuid.UUID(inbox_id))
            ib_obj.expires_at = tomorrow
            await session.commit()

        # 4. Extend the private inbox (Plus Family / Pro tier adds +14 days)
        ext_res = await client.post(
            f"/api/v1/inboxes/{inbox_id}/extend",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert ext_res.status_code == 200
        new_expires = datetime.fromisoformat(ext_res.json()["expires_at"].replace("Z", "+00:00"))
        if new_expires.tzinfo is None:
            new_expires = new_expires.replace(tzinfo=UTC)
        diff = (new_expires - tomorrow).total_seconds()
        # Should be roughly 14 days (1209600s) extension on Plus Family (7d on Personal)
        assert 1200000 <= diff <= 1220000



class TestGuestMessageDelete:
    async def test_delete_message_success(self, client: AsyncClient, test_db):
        # 1. Create inbox
        res = await client.post("/api/v1/inboxes")
        assert res.status_code == 201
        inbox_data = res.json()
        inbox_id = uuid.UUID(inbox_data["id"])
        token = inbox_data["access_token"]

        # 2. Inject a message directly into DB
        msg_id = uuid.uuid4()
        async with test_db() as session:
            msg = Message(
                id=msg_id,
                inbox_id=inbox_id,
                from_address="sender@example.com",
                from_name="Test Sender",
                subject="Welcome to our platform",
                received_at=datetime.now(UTC),
                expires_at=datetime.now(UTC) + timedelta(minutes=10),
                is_read=False,
                is_quarantined=False,
            )
            session.add(msg)
            await session.commit()

        # 3. Verify message is in inbox list
        list_res = await client.get(
            f"/api/v1/inboxes/{inbox_id}/messages",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert list_res.status_code == 200
        assert len(list_res.json()) == 1
        assert list_res.json()[0]["id"] == str(msg_id)

        # 4. Delete message
        del_res = await client.delete(
            f"/api/v1/messages/{msg_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert del_res.status_code == 204

        # 5. Verify message is gone from list
        list_res2 = await client.get(
            f"/api/v1/inboxes/{inbox_id}/messages",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert list_res2.status_code == 200
        assert len(list_res2.json()) == 0

    async def test_delete_message_unauthorized(self, client: AsyncClient, test_db):
        res = await client.post("/api/v1/inboxes")
        inbox_id = uuid.UUID(res.json()["id"])
        msg_id = uuid.uuid4()

        async with test_db() as session:
            msg = Message(
                id=msg_id,
                inbox_id=inbox_id,
                from_address="sender@example.com",
                subject="Test",
                received_at=datetime.now(UTC),
                expires_at=datetime.now(UTC) + timedelta(minutes=10),
            )
            session.add(msg)
            await session.commit()

        del_res = await client.delete(f"/api/v1/messages/{msg_id}")
        assert del_res.status_code == 401
