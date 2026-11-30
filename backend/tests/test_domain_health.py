"""
Unit tests for Domain DNS Health Evaluation and Worker.
"""
from __future__ import annotations

import uuid
from unittest.mock import patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from auth.security import create_access_token, hash_password
from database import Base, get_db
from main import app
from models import Domain, Plan, User
from workers.domain_health_worker import _async_check_all_domains, evaluate_domain_health

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


def test_evaluate_domain_health_healthy():
    with patch("workers.domain_health_worker.verify_domain_dns", return_value=(True, "TXT verified")), \
         patch("workers.domain_health_worker.check_domain_mx", return_value=(True, ["10 in-1-mx.mail.example.com"])):
        result = evaluate_domain_health("example.com", "token123")
        assert result["health_status"] == "healthy"
        assert result["health_details"]["txt_valid"] is True
        assert result["health_details"]["mx_valid"] is True
        assert "in-1-mx.mail.example.com" in result["health_details"]["mx_records"][0]


def test_evaluate_domain_health_warning_mx_missing():
    with patch("workers.domain_health_worker.verify_domain_dns", return_value=(True, "TXT verified")), \
         patch("workers.domain_health_worker.check_domain_mx", return_value=(False, [])):
        result = evaluate_domain_health("example.com", "token123")
        assert result["health_status"] == "warning"
        assert result["health_details"]["txt_valid"] is True
        assert result["health_details"]["mx_valid"] is False


def test_evaluate_domain_health_error_txt_failed():
    with patch("workers.domain_health_worker.verify_domain_dns", return_value=(False, "TXT missing")), \
         patch("workers.domain_health_worker.check_domain_mx", return_value=(True, ["10 in-1-mx.mail.example.com"])):
        result = evaluate_domain_health("example.com", "token123")
        assert result["health_status"] == "error"
        assert result["health_details"]["txt_valid"] is False


def test_evaluate_domain_health_missing_token():
    result = evaluate_domain_health("example.com", None)
    assert result["health_status"] == "error"
    assert "Missing verification token" in result["health_details"]["txt_message"]


@pytest_asyncio.fixture
async def domain_health_fixture():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    async with session_factory() as db:
        prem_plan = Plan(
            name="plus",
            display_name="Plus Plan",
            max_inboxes=10,
            api_access=True,
            webhook_access=True,
            custom_domain_access=True,
        )
        db.add(prem_plan)
        await db.commit()

        user = User(
            email=f"health_{uuid.uuid4().hex[:6]}@example.com",
            password_hash=hash_password("Password123!"),
            plan_id=prem_plan.id,
            plan=prem_plan,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)

        domain = Domain(
            domain="custom-worker-test.org",
            owner_user_id=user.id,
            is_verified=True,
            is_system_domain=False,
            verification_token="testtok123",
            region="in-1",
        )
        db.add(domain)
        await db.commit()
        await db.refresh(domain)

    yield {
        "engine": engine,
        "session_factory": session_factory,
        "user": user,
        "domain": domain,
    }

    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.mark.asyncio
async def test_async_check_all_domains_worker(domain_health_fixture):
    session_factory = domain_health_fixture["session_factory"]

    with patch("workers.domain_health_worker.AsyncSessionLocal", session_factory), \
         patch("workers.domain_health_worker.verify_domain_dns", return_value=(True, "Verified")), \
         patch("workers.domain_health_worker.check_domain_mx", return_value=(True, ["10 in-1-mx.mail.example.com"])):
        counts = await _async_check_all_domains()
        assert counts["checked"] >= 1
        assert counts["healthy"] >= 1


@pytest.mark.asyncio
async def test_on_demand_domain_health_check_endpoint(domain_health_fixture):
    user = domain_health_fixture["user"]
    domain = domain_health_fixture["domain"]
    token = create_access_token(user.id, user.email)
    domain_id = str(domain.id)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        with patch("workers.domain_health_worker.verify_domain_dns", return_value=(True, "TXT ok")), \
             patch("workers.domain_health_worker.check_domain_mx", return_value=(False, [])):
            resp = await client.post(
                f"/api/v1/domains/{domain_id}/health-check",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["id"] == domain_id
            assert data["health_status"] == "warning"
            assert data["health_details"]["txt_valid"] is True
            assert data["health_details"]["mx_valid"] is False
            assert data["last_health_check_at"] is not None
