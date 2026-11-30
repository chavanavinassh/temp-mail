"""
Tests for inbox CRUD operations.
Uses an in-memory SQLite database via aiosqlite.
"""
from __future__ import annotations

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from database import Base, get_db
from main import app

# Use SQLite for tests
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
    yield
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


class TestCreateInbox:
    async def test_create_inbox_success(self, client: AsyncClient):
        response = await client.post("/api/v1/inboxes")
        assert response.status_code == 201
        data = response.json()
        assert "id" in data
        assert "address" in data
        assert "access_token" in data
        assert data["status"] == "active"
        assert data["plan_type"] == "free"
        # Access token must be present (returned once)
        assert len(data["access_token"]) > 20

    async def test_inbox_address_has_correct_domain(self, client: AsyncClient):
        response = await client.post("/api/v1/inboxes")
        assert response.status_code == 201
        address = response.json()["address"]
        assert "@" in address

    async def test_two_inboxes_have_different_addresses(self, client: AsyncClient):
        r1 = await client.post("/api/v1/inboxes")
        r2 = await client.post("/api/v1/inboxes")
        assert r1.json()["address"] != r2.json()["address"]

    async def test_create_inbox_with_label(self, client: AsyncClient):
        response = await client.post("/api/v1/inboxes", json={"custom_label": "Test Label"})
        assert response.status_code == 201
        assert response.json()["custom_label"] == "Test Label"


class TestGetInbox:
    async def test_get_inbox_with_valid_token(self, client: AsyncClient):
        create_resp = await client.post("/api/v1/inboxes")
        inbox_id = create_resp.json()["id"]
        token = create_resp.json()["access_token"]

        get_resp = await client.get(
            f"/api/v1/inboxes/{inbox_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert get_resp.status_code == 200
        assert get_resp.json()["id"] == inbox_id

    async def test_get_inbox_without_token_returns_401(self, client: AsyncClient):
        create_resp = await client.post("/api/v1/inboxes")
        inbox_id = create_resp.json()["id"]
        get_resp = await client.get(f"/api/v1/inboxes/{inbox_id}")
        assert get_resp.status_code == 401

    async def test_get_inbox_with_wrong_token_returns_403(self, client: AsyncClient):
        create_resp = await client.post("/api/v1/inboxes")
        inbox_id = create_resp.json()["id"]
        get_resp = await client.get(
            f"/api/v1/inboxes/{inbox_id}",
            headers={"Authorization": "Bearer wrong-token-value"},
        )
        assert get_resp.status_code == 403

    async def test_get_nonexistent_inbox_returns_404(self, client: AsyncClient):
        import uuid
        fake_id = str(uuid.uuid4())
        get_resp = await client.get(
            f"/api/v1/inboxes/{fake_id}",
            headers={"Authorization": "Bearer sometoken"},
        )
        assert get_resp.status_code == 404


class TestDeleteInbox:
    async def test_delete_inbox_success(self, client: AsyncClient):
        create_resp = await client.post("/api/v1/inboxes")
        inbox_id = create_resp.json()["id"]
        token = create_resp.json()["access_token"]

        del_resp = await client.delete(
            f"/api/v1/inboxes/{inbox_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert del_resp.status_code == 204

    async def test_delete_inbox_without_token_returns_401(self, client: AsyncClient):
        create_resp = await client.post("/api/v1/inboxes")
        inbox_id = create_resp.json()["id"]
        del_resp = await client.delete(f"/api/v1/inboxes/{inbox_id}")
        assert del_resp.status_code == 401


class TestHealthEndpoint:
    async def test_health_returns_ok(self, client: AsyncClient):
        resp = await client.get("/api/v1/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


class TestNoSendEndpoints:
    """Verify no send/reply/forward endpoints exist anywhere."""

    async def test_no_send_endpoint(self, client: AsyncClient):
        for path in ["/api/v1/send", "/api/v1/messages/send", "/api/v1/relay"]:
            resp = await client.post(path, json={})
            assert resp.status_code in (404, 405), f"Unexpected POST endpoint found: {path}"

    async def test_no_smtp_relay_endpoint(self, client: AsyncClient):
        for path in ["/api/v1/forward", "/api/v1/reply", "/api/v1/compose"]:
            resp = await client.post(path, json={})
            assert resp.status_code in (404, 405), f"Unexpected POST endpoint found: {path}"

    async def test_internal_endpoint_not_in_public_docs(self, client: AsyncClient):
        """Internal endpoints must not appear in the public OpenAPI schema."""
        # In production, docs are disabled entirely. In dev, /internal is not in schema.
        resp = await client.get("/api/openapi.json")
        if resp.status_code == 200:
            paths = resp.json().get("paths", {})
            for path in paths:
                assert not path.startswith("/internal"), f"Internal path exposed: {path}"
