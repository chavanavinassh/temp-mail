"""
Tests for Cloudflare Turnstile CAPTCHA verification module and inbox creation enforcement.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from config import get_settings
from database import Base, get_db
from main import app
from security.captcha import verify_turnstile_token

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest.mark.asyncio
async def test_turnstile_bypassed_when_secret_not_configured():
    # settings.turnstile_secret_key is empty string by default
    result = await verify_turnstile_token(None)
    assert result is True

    result2 = await verify_turnstile_token("any-token")
    assert result2 is True


@pytest.mark.asyncio
async def test_turnstile_fails_when_token_missing_and_secret_set():
    with patch.object(get_settings(), "turnstile_secret_key", "0x4AAAAAAtestsecret"):
        result = await verify_turnstile_token(None)
        assert result is False

        result_empty = await verify_turnstile_token("")
        assert result_empty is False


@pytest.mark.asyncio
async def test_turnstile_verification_success():
    with patch.object(get_settings(), "turnstile_secret_key", "0x4AAAAAAtestsecret"), \
         patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = Response(200, json={"success": True})

        result = await verify_turnstile_token("valid-turnstile-token", remote_ip="1.2.3.4")
        assert result is True


@pytest.mark.asyncio
async def test_turnstile_verification_failure():
    with patch.object(get_settings(), "turnstile_secret_key", "0x4AAAAAAtestsecret"), \
         patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = Response(200, json={"success": False, "error-codes": ["invalid-input-response"]})

        result = await verify_turnstile_token("invalid-turnstile-token")
        assert result is False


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
async def test_inbox_creation_captcha_enforcement(test_client):
    ac, _ = test_client

    with patch.object(get_settings(), "turnstile_secret_key", "0x4AAAAAAtestsecret"):
        # 1. Creation with invalid token -> 400 Bad Request
        with patch("security.captcha.verify_turnstile_token", new_callable=AsyncMock) as mock_verify:
            mock_verify.return_value = False

            res = await ac.post("/api/v1/inboxes", json={"turnstile_token": "bad-token"})
            assert res.status_code == 400
            assert "CAPTCHA" in res.json()["detail"]

        # 2. Creation with valid token -> 201 Created
        with patch("security.captcha.verify_turnstile_token", new_callable=AsyncMock) as mock_verify:
            mock_verify.return_value = True

            res = await ac.post("/api/v1/inboxes", json={"turnstile_token": "good-token"})
            assert res.status_code == 201
            assert "address" in res.json()
