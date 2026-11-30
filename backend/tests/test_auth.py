"""
Tests for user authentication, registration, session management, and Argon2id hashing.
"""
from __future__ import annotations

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from auth.security import verify_password
from database import Base, get_db
from main import app
from models import SecurityEvent, User, UserSession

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


class TestRegistration:
    async def test_register_success(self, test_client):
        client, session_factory = test_client
        payload = {
            "email": "user1@example.com",
            "password": "StrongPassword123!",
        }
        res = await client.post("/api/v1/auth/register", json=payload)
        assert res.status_code == 201
        data = res.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["user"]["email"] == "user1@example.com"
        assert data["user"]["plan_type"] == "free"

        # Verify password stored as Argon2id hash in DB
        async with session_factory() as db:
            user_res = await db.execute(select(User).where(User.email == "user1@example.com"))
            user = user_res.scalar_one()
            assert user.password_hash != payload["password"]
            assert verify_password(payload["password"], user.password_hash)

            # Verify session was created
            sess_res = await db.execute(select(UserSession).where(UserSession.user_id == user.id))
            session = sess_res.scalar_one()
            assert session.revoked is False

    async def test_register_duplicate_email_fails(self, test_client):
        client, _ = test_client
        payload = {
            "email": "dup@example.com",
            "password": "StrongPassword123!",
        }
        r1 = await client.post("/api/v1/auth/register", json=payload)
        assert r1.status_code == 201
        r2 = await client.post("/api/v1/auth/register", json=payload)
        assert r2.status_code == 409

    async def test_register_weak_password_rejected(self, test_client):
        client, _ = test_client
        # Missing uppercase and digits
        payload = {"email": "weak@example.com", "password": "weakpasswordonly"}
        res = await client.post("/api/v1/auth/register", json=payload)
        assert res.status_code == 422


class TestLoginAndSession:
    async def test_login_success(self, test_client):
        client, _ = test_client
        register_payload = {"email": "login@example.com", "password": "SecurePassword123!"}
        await client.post("/api/v1/auth/register", json=register_payload)

        login_res = await client.post(
            "/api/v1/auth/login",
            json={"email": "login@example.com", "password": "SecurePassword123!"},
        )
        assert login_res.status_code == 200
        data = login_res.json()
        assert "access_token" in data
        assert "refresh_token" in data

    async def test_login_wrong_password_audited(self, test_client):
        client, session_factory = test_client
        register_payload = {"email": "audittest@example.com", "password": "SecurePassword123!"}
        await client.post("/api/v1/auth/register", json=register_payload)

        bad_res = await client.post(
            "/api/v1/auth/login",
            json={"email": "audittest@example.com", "password": "WrongPassword123!"},
        )
        assert bad_res.status_code == 401

        # Check security audit event
        async with session_factory() as db:
            sec_res = await db.execute(
                select(SecurityEvent).where(SecurityEvent.event_type == "auth_failure")
            )
            event = sec_res.scalar_one_or_none()
            assert event is not None

    async def test_refresh_token_rotation(self, test_client):
        client, _ = test_client
        reg_res = await client.post(
            "/api/v1/auth/register",
            json={"email": "refresh@example.com", "password": "SecurePassword123!"},
        )
        old_refresh = reg_res.json()["refresh_token"]

        ref_res = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": old_refresh},
        )
        assert ref_res.status_code == 200
        new_data = ref_res.json()
        assert "access_token" in new_data
        assert "refresh_token" in new_data
        assert new_data["refresh_token"] != old_refresh

        # Using old refresh token should now fail (token rotation)
        fail_res = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": old_refresh},
        )
        assert fail_res.status_code == 401

    async def test_logout_revokes_session(self, test_client):
        client, _ = test_client
        reg_res = await client.post(
            "/api/v1/auth/register",
            json={"email": "logout@example.com", "password": "SecurePassword123!"},
        )
        access_token = reg_res.json()["access_token"]
        refresh_token = reg_res.json()["refresh_token"]

        # Logout
        logout_res = await client.post(
            "/api/v1/auth/logout",
            json={"refresh_token": refresh_token},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert logout_res.status_code == 204

        # Refreshing with logged out session fails
        refresh_fail = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )
        assert refresh_fail.status_code == 401

    async def test_get_me(self, test_client):
        client, _ = test_client
        reg_res = await client.post(
            "/api/v1/auth/register",
            json={"email": "me@example.com", "password": "SecurePassword123!"},
        )
        token = reg_res.json()["access_token"]

        me_res = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me_res.status_code == 200
        assert me_res.json()["email"] == "me@example.com"
