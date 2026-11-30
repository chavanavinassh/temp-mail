"""
Tests for user-owned private inboxes: creation, quota enforcement, and cross-user isolation.
"""
from __future__ import annotations

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from database import Base, get_db
from main import app

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def test_env():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Create User A
        res_a = await ac.post(
            "/api/v1/auth/register",
            json={"email": "usera@example.com", "password": "Password12345!"},
        )
        token_a = res_a.json()["access_token"]

        # Create User B
        res_b = await ac.post(
            "/api/v1/auth/register",
            json={"email": "userb@example.com", "password": "Password12345!"},
        )
        token_b = res_b.json()["access_token"]

        yield ac, token_a, token_b, session_factory

    app.dependency_overrides.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


class TestUserInboxes:
    async def test_create_user_inbox_success(self, test_env):
        client, token_a, *_ = test_env
        res = await client.post(
            "/api/v1/users/me/inboxes",
            json={"custom_label": "My Primary"},
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res.status_code == 201
        data = res.json()
        assert "address" in data
        assert data["custom_label"] == "My Primary"
        assert data["status"] == "active"

    async def test_user_inboxes_list(self, test_env):
        client, token_a, *_ = test_env
        await client.post(
            "/api/v1/users/me/inboxes",
            json={"custom_label": "Inbox 1"},
            headers={"Authorization": f"Bearer {token_a}"},
        )
        res = await client.get(
            "/api/v1/users/me/inboxes",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res.status_code == 200
        inboxes = res.json()
        assert len(inboxes) == 1
        assert inboxes[0]["custom_label"] == "Inbox 1"

    async def test_plan_max_inboxes_quota_enforced(self, test_env):
        client, token_a, *_ = test_env
        # Free plan allows 1 inbox
        r1 = await client.post(
            "/api/v1/users/me/inboxes",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert r1.status_code == 201

        # Second creation should be rejected with 403 (quota exceeded)
        r2 = await client.post(
            "/api/v1/users/me/inboxes",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert r2.status_code == 403
        assert "limit reached" in r2.json()["detail"].lower()

    async def test_cross_user_isolation(self, test_env):
        """User B must not be able to read or access User A's private inbox."""
        client, token_a, token_b, *_ = test_env
        create_res = await client.post(
            "/api/v1/users/me/inboxes",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        inbox_id = create_res.json()["id"]

        # User A can access
        res_a = await client.get(
            f"/api/v1/inboxes/{inbox_id}",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res_a.status_code == 200

        # User B cannot access User A's inbox
        res_b = await client.get(
            f"/api/v1/inboxes/{inbox_id}",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert res_b.status_code == 403

        # User B cannot delete User A's inbox
        del_b = await client.delete(
            f"/api/v1/users/me/inboxes/{inbox_id}",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert del_b.status_code == 404

    async def test_delete_user_inbox(self, test_env):
        client, token_a, *_ = test_env
        create_res = await client.post(
            "/api/v1/users/me/inboxes",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        inbox_id = create_res.json()["id"]

        del_res = await client.delete(
            f"/api/v1/users/me/inboxes/{inbox_id}",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert del_res.status_code == 204

        # List should now be empty
        list_res = await client.get(
            "/api/v1/users/me/inboxes",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert len(list_res.json()) == 0

    async def test_get_user_usage(self, test_env):
        client, token_a, *_ = test_env
        await client.post(
            "/api/v1/users/me/inboxes",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        res = await client.get(
            "/api/v1/users/me/usage",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["inbox_count"] == 1
        assert data["max_inboxes"] == 1
        assert data["plan_name"] == "free"

    async def test_create_custom_alias_denied_for_free_tier(self, test_env):
        """Free tier user cannot specify custom_alias."""
        client, token_a, *_ = test_env
        res = await client.post(
            "/api/v1/users/me/inboxes",
            json={"custom_alias": "mycustomalias"},
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res.status_code == 403
        assert "Personal" in res.json()["detail"]

    async def test_create_custom_alias_reserved_rejected(self, test_env):
        """Reserved alias like postmaster, abuse, admin rejected."""
        client, token_a, _, session_factory = test_env
        from sqlalchemy import select

        from models import Plan, User
        from routers.billing import _ensure_seeded_plans
        async with session_factory() as db:
            await _ensure_seeded_plans(db)
            prem = (await db.execute(select(Plan).where(Plan.name == "plus"))).scalar_one()
            user = (await db.execute(select(User).where(User.email == "usera@example.com"))).scalar_one()
            user.plan_id = prem.id
            await db.commit()

        res = await client.post(
            "/api/v1/users/me/inboxes",
            json={"custom_alias": "abuse"},
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res.status_code == 400
        assert "reserved" in res.json()["detail"]

    async def test_create_custom_alias_success_and_conflict(self, test_env):
        """Personal tier can create custom alias, and duplicate creation returns 409."""
        client, token_a, _, session_factory = test_env
        from sqlalchemy import select

        from models import Plan, User
        from routers.billing import _ensure_seeded_plans
        async with session_factory() as db:
            await _ensure_seeded_plans(db)
            personal = (await db.execute(select(Plan).where(Plan.name == "personal"))).scalar_one()
            user = (await db.execute(select(User).where(User.email == "usera@example.com"))).scalar_one()
            user.plan_id = personal.id
            await db.commit()

        res = await client.post(
            "/api/v1/users/me/inboxes",
            json={"custom_alias": "qa-testing-vip", "custom_label": "VIP QA"},
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res.status_code == 201
        data = res.json()
        assert data["address"].startswith("qa-testing-vip@")
        assert data["custom_label"] == "VIP QA"

        # Attempt duplicate creation
        res_dup = await client.post(
            "/api/v1/users/me/inboxes",
            json={"custom_alias": "qa-testing-vip"},
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res_dup.status_code == 409
        assert "already in use" in res_dup.json()["detail"]

    async def test_shared_family_otp_feed(self, test_env):
        """Invited active family member on Plus Family sees owner's OTPs in Smart OTP feed."""
        from datetime import UTC, datetime, timedelta
        import uuid
        from sqlalchemy import select
        from models import Inbox, Message, Plan, TeamMember, User
        from routers.billing import _ensure_seeded_plans

        client, token_a, token_b, session_factory = test_env
        async with session_factory() as db:
            await _ensure_seeded_plans(db)
            plus_plan = (await db.execute(select(Plan).where(Plan.name == "plus"))).scalar_one()
            personal_plan = (await db.execute(select(Plan).where(Plan.name == "personal"))).scalar_one()

            owner = (await db.execute(select(User).where(User.email == "usera@example.com"))).scalar_one()
            member = (await db.execute(select(User).where(User.email == "userb@example.com"))).scalar_one()
            owner.plan_id = plus_plan.id
            member.plan_id = personal_plan.id

            family_inbox = Inbox(
                id=uuid.uuid4(),
                address=f"family_{uuid.uuid4().hex[:6]}@tempmail.dev",
                user_id=owner.id,
                access_token_hash="hash_family",
                plan_type="plus",
                expires_at=datetime.now(UTC) + timedelta(days=30),
            )
            db.add(family_inbox)
            await db.flush()

            db.add(
                Message(
                    id=uuid.uuid4(),
                    inbox_id=family_inbox.id,
                    from_address="noreply@netflix.com",
                    subject="Your Netflix verification code",
                    received_at=datetime.now(UTC),
                    expires_at=datetime.now(UTC) + timedelta(days=30),
                    otp_detected=True,
                    otp_code="849201",
                    otp_service="Netflix",
                )
            )
            db.add(
                TeamMember(
                    organization_user_id=owner.id,
                    member_user_id=member.id,
                    invite_email=member.email,
                    invite_token=f"inv_{uuid.uuid4().hex[:8]}",
                    role="member",
                    status="active",
                )
            )
            await db.commit()
            expected_addr = family_inbox.address

        res_feed = await client.get(
            "/api/v1/users/otp-feed",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert res_feed.status_code == 200
        otps = res_feed.json()["otps"]
        assert any(o["otp_code"] == "849201" and o["inbox_address"] == expected_addr for o in otps)
