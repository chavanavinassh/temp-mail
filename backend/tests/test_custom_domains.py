"""
Tests for Custom Domains engine:
- Plan gating (custom_domain_access: Plus, Pro).
- Domain syntax validation and system domain protection.
- DNS TXT verification challenge resolver (dnspython).
- Regional routing automatic provisioning upon verification.
- Recipient validation for verified custom domains.
- Private inbox creation with verified custom domain.
- Domain deletion and cascade cleanup.
"""
from __future__ import annotations

import uuid
from unittest.mock import MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from auth.security import create_access_token
from database import Base, get_db
from main import app
from models import Domain, Plan, RegionalRoute, User

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def domains_fixture():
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
                max_inboxes=5,
                api_access=True,
                webhook_access=False,
                custom_domain_access=False,
            ),
            Plan(
                name="plus",
                display_name="Plus Plan",
                max_inboxes=25,
                api_access=True,
                webhook_access=True,
                custom_domain_access=True,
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


@pytest.mark.asyncio
async def test_register_domain_plan_denied(domains_fixture):
    """Users without custom_domain_access cannot register custom domains."""
    client, session_factory = domains_fixture

    async with session_factory() as db:
        basic_plan = (await db.execute(select(Plan).where(Plan.name == "personal"))).scalar_one()
        user = User(
            email="basic_user@example.com",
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
        "/api/v1/domains",
        json={"domain": "mycustombrand.com"},
        headers=headers,
    )
    assert resp.status_code == 403
    assert "Custom domain access is not enabled" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_register_and_list_custom_domains(domains_fixture):
    """Premium user can register domain, get DNS instructions, and list domains."""
    client, session_factory = domains_fixture

    async with session_factory() as db:
        premium_plan = (await db.execute(select(Plan).where(Plan.name == "plus"))).scalar_one()
        user = User(
            email="prem_dom@example.com",
            is_active=True,
            is_verified=True,
            plan_id=premium_plan.id,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        user_id = user.id
        user_email = user.email

    token = create_access_token(user_id, user_email)
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Register valid custom domain
    reg_resp = await client.post(
        "/api/v1/domains",
        json={"domain": "acme-corp.com"},
        headers=headers,
    )
    assert reg_resp.status_code == 201
    reg_data = reg_resp.json()
    assert reg_data["domain"] == "acme-corp.com"
    assert reg_data["is_verified"] is False
    assert len(reg_data["dns_instructions"]) == 2
    txt_rec = next(d for d in reg_data["dns_instructions"] if d["record_type"] == "TXT")
    assert "tempmail-verify=" in txt_rec["value"]
    mx_rec = next(d for d in reg_data["dns_instructions"] if d["record_type"] == "MX")
    assert mx_rec["priority"] == 10

    # 2. Reject system domain
    sys_resp = await client.post(
        "/api/v1/domains",
        json={"domain": "mail.example.com"},
        headers=headers,
    )
    assert sys_resp.status_code == 400
    assert "Cannot register platform system domains" in sys_resp.json()["detail"]

    # 3. List domains
    list_resp = await client.get("/api/v1/domains", headers=headers)
    assert list_resp.status_code == 200
    dom_list = list_resp.json()
    assert len(dom_list) == 1
    assert dom_list[0]["domain"] == "acme-corp.com"


@pytest.mark.asyncio
async def test_verify_domain_dns_success_and_failure(domains_fixture):
    """Test DNS verification with mock TXT resolver."""
    client, session_factory = domains_fixture

    async with session_factory() as db:
        premium_plan = (await db.execute(select(Plan).where(Plan.name == "plus"))).scalar_one()
        user = User(
            email="dns_verifier@example.com",
            is_active=True,
            is_verified=True,
            plan_id=premium_plan.id,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        user_id = user.id
        user_email = user.email

    token = create_access_token(user_id, user_email)
    headers = {"Authorization": f"Bearer {token}"}

    reg_resp = await client.post(
        "/api/v1/domains",
        json={"domain": "verify-me.com"},
        headers=headers,
    )
    domain_id = reg_resp.json()["id"]
    verification_token = reg_resp.json()["verification_token"]

    # 1. Verification Failure: dns returns no matching record
    with patch("services.domain_service.dns.resolver.Resolver.resolve") as mock_resolve:
        mock_rdata = MagicMock()
        mock_rdata.strings = [b"v=spf1 -all"]
        mock_resolve.return_value = [mock_rdata]

        fail_resp = await client.post(f"/api/v1/domains/{domain_id}/verify", headers=headers)
        assert fail_resp.status_code == 200
        assert fail_resp.json()["is_verified"] is False
        assert "not found" in fail_resp.json()["message"].lower()

    # 2. Verification Success: dns returns matching token
    with patch("services.domain_service.dns.resolver.Resolver.resolve") as mock_resolve:
        mock_rdata = MagicMock()
        mock_rdata.strings = [f"tempmail-verify={verification_token}".encode()]
        mock_resolve.return_value = [mock_rdata]

        ok_resp = await client.post(f"/api/v1/domains/{domain_id}/verify", headers=headers)
        assert ok_resp.status_code == 200
        assert ok_resp.json()["is_verified"] is True

        # Check database reflects is_verified = True and RegionalRoute is created
        async with session_factory() as db:
            d_obj = (await db.execute(select(Domain).where(Domain.id == uuid.UUID(domain_id)))).scalar_one()
            assert d_obj.is_verified is True
            route = (await db.execute(select(RegionalRoute).where(RegionalRoute.domain_id == d_obj.id))).scalar_one()
            assert route.mx_host == "in-1-mx.mail.example.com"


@pytest.mark.asyncio
async def test_create_user_inbox_with_verified_domain(domains_fixture):
    """User can create an inbox on a verified custom domain, and recipient validator approves it."""
    client, session_factory = domains_fixture

    async with session_factory() as db:
        premium_plan = (await db.execute(select(Plan).where(Plan.name == "plus"))).scalar_one()
        user = User(
            email="custom_inbox_user@example.com",
            is_active=True,
            is_verified=True,
            plan_id=premium_plan.id,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)

        # Add verified custom domain
        custom_dom = Domain(
            domain="custom-brand.org",
            owner_user_id=user.id,
            is_verified=True,
            verification_token="token123",
            region="in-1",
        )
        db.add(custom_dom)
        await db.commit()

        user_id = user.id
        user_email = user.email

    token = create_access_token(user_id, user_email)
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Create inbox with verified custom domain
    create_resp = await client.post(
        "/api/v1/users/me/inboxes",
        json={"domain": "custom-brand.org", "custom_label": "VIP Inbound"},
        headers=headers,
    )
    assert create_resp.status_code == 201
    inbox_data = create_resp.json()
    assert inbox_data["address"].endswith("@custom-brand.org")
    inbox_address = inbox_data["address"]

    # 2. Test Postfix recipient validator internal endpoint
    val_resp = await client.post("/internal/validate-recipient", json={"address": inbox_address})
    assert val_resp.status_code == 200
    assert val_resp.json()["valid"] is True

    # 3. Test non-existent recipient on custom domain is rejected
    val_fake = await client.post("/internal/validate-recipient", json={"address": "nobody@custom-brand.org"})
    assert val_fake.status_code == 200
    assert val_fake.json()["valid"] is False

    # 4. Reject unverified domain for inbox creation
    unver_resp = await client.post(
        "/api/v1/users/me/inboxes",
        json={"domain": "unverified-domain.com"},
        headers=headers,
    )
    assert unver_resp.status_code == 400


@pytest.mark.asyncio
async def test_delete_custom_domain(domains_fixture):
    """Deleting a custom domain removes it from database."""
    client, session_factory = domains_fixture

    async with session_factory() as db:
        premium_plan = (await db.execute(select(Plan).where(Plan.name == "plus"))).scalar_one()
        user = User(
            email="del_dom@example.com",
            is_active=True,
            is_verified=True,
            plan_id=premium_plan.id,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)

        custom_dom = Domain(
            domain="delete-me.net",
            owner_user_id=user.id,
            is_verified=False,
            region="in-1",
        )
        db.add(custom_dom)
        await db.commit()
        domain_id = custom_dom.id
        user_id = user.id
        user_email = user.email

    token = create_access_token(user_id, user_email)
    headers = {"Authorization": f"Bearer {token}"}

    del_resp = await client.delete(f"/api/v1/domains/{domain_id}", headers=headers)
    assert del_resp.status_code == 204

    # Verify gone
    list_resp = await client.get("/api/v1/domains", headers=headers)
    assert len(list_resp.json()) == 0
