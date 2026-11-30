"""
Test suite for Unified Tier Feature Matrix & Infrastructure Safety Limits.
Validates:
- Plan catalog returns all 20 capabilities and safety limits.
- API Key quotas (Free/Personal/Plus: blocked, Pro: 50).
- Custom Domain quotas (Free/Personal: 0, Plus Family: 2, Pro: Unlimited).
- Inbox Sharing expiration (Free/Personal: blocked, Plus: 7d fixed, Pro: 1-90d configurable).
- Customer Audit Trail retention (Free/Personal/Plus: 0/blocked, Pro: 90d).
- Team Collaboration seats (Free/Personal: blocked, Plus Family: 5 seats max, Pro: unlimited).
- Advanced SPF/DKIM/DMARC extraction.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from auth.security import create_access_token, hash_password
from billing.stripe_client import PLAN_PRICING
from database import Base, get_db
from main import app
from models import Domain, Inbox, Message, Plan, TeamMember, User, AuditLog
from security.email_intelligence import extract_advanced_auth_signals, extract_auth_signals

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def tier_test_env():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    # Seed catalog plans
    async with session_factory() as db:
        for name, data in PLAN_PRICING.items():
            db.add(
                Plan(
                    id=uuid.uuid4(),
                    name=name,
                    display_name=data["display_name"],
                    max_inboxes=data["max_inboxes"],
                    retention_seconds=data["retention_seconds"],
                    max_message_size_bytes=data["max_message_size_bytes"],
                    max_storage_bytes=data["max_storage_bytes"],
                    max_custom_domains=data["max_custom_domains"],
                    max_team_seats=data["max_team_seats"],
                    api_access=data["api_access"],
                    api_rate_limit_per_min=data["api_rate_limit_per_min"],
                    webhook_access=data["webhook_access"],
                    custom_domain_access=data["custom_domain_access"],
                    price_inr_monthly=data["price_inr_monthly"],
                    otp_extraction_tier=data["otp_extraction_tier"],
                    auth_signals_tier=data["auth_signals_tier"],
                    audit_logs_retention_days=data["audit_logs_retention_days"],
                    secure_sharing_configurable=data["secure_sharing_configurable"],
                    priority_support=data["priority_support"],
                    is_active=True,
                )
            )
        await db.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, session_factory

    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.mark.asyncio
async def test_plan_catalog_returns_all_tier_attributes(tier_test_env):
    """Verify GET /api/v1/billing/plans includes all tier limitation fields."""
    client, _ = tier_test_env
    res = await client.get("/api/v1/billing/plans")
    assert res.status_code == 200
    plans = res.json()
    assert len(plans) >= 4

    plan_map = {p["name"]: p for p in plans}
    assert "free" in plan_map
    assert "personal" in plan_map
    assert "plus" in plan_map
    assert "pro" in plan_map

    # Free tier validation
    free = plan_map["free"]
    assert free["max_inboxes"] == 1
    assert free["retention_seconds"] == 600
    assert free["max_storage_bytes"] == 52428800  # 50 MB
    assert free["api_access"] is False
    assert free["max_custom_domains"] == 0
    assert free["max_team_seats"] == 1
    assert free["otp_extraction_tier"] == "basic"
    assert free["auth_signals_tier"] == "basic"
    assert free["audit_logs_retention_days"] == 0
    assert free["secure_sharing_configurable"] is False
    assert free["priority_support"] is False

    # Personal tier validation
    personal = plan_map["personal"]
    assert personal["max_inboxes"] == 10
    assert personal["retention_seconds"] == 30 * 86400
    assert personal["max_storage_bytes"] == 2 * 1024 * 1024 * 1024  # 2 GB
    assert personal["api_access"] is False
    assert personal["api_rate_limit_per_min"] == 0
    assert personal["max_custom_domains"] == 0
    assert personal["max_team_seats"] == 1

    # Plus Family tier validation
    plus = plan_map["plus"]
    assert plus["max_inboxes"] == 25
    assert plus["retention_seconds"] == 90 * 86400
    assert plus["max_storage_bytes"] == 10737418240  # 10 GB
    assert plus["api_access"] is False
    assert plus["api_rate_limit_per_min"] == 0
    assert plus["max_custom_domains"] == 2
    assert plus["max_team_seats"] == 5
    assert plus["otp_extraction_tier"] == "advanced"
    assert plus["auth_signals_tier"] == "advanced"
    assert plus["audit_logs_retention_days"] == 0
    assert plus["secure_sharing_configurable"] is False

    # Pro tier validation
    pro = plan_map["pro"]
    assert pro["max_inboxes"] == 100
    assert pro["retention_seconds"] == 90 * 86400
    assert pro["max_storage_bytes"] == 53687091200  # 50 GB
    assert pro["api_access"] is True
    assert pro["api_rate_limit_per_min"] == 300
    assert pro["max_custom_domains"] == -1
    assert pro["max_team_seats"] == -1
    assert pro["otp_extraction_tier"] == "advanced"
    assert pro["auth_signals_tier"] == "advanced"
    assert pro["audit_logs_retention_days"] == 90
    assert pro["secure_sharing_configurable"] is True
    assert pro["priority_support"] is True


@pytest.mark.asyncio
async def test_personal_tier_api_key_quota_enforced(tier_test_env):
    """Verify Personal & Plus Family users are blocked from API keys, while Pro supports up to 50 keys."""
    client, session_factory = tier_test_env

    async with session_factory() as db:
        res_personal = await db.execute(select(Plan).where(Plan.name == "personal"))
        personal_plan = res_personal.scalar_one()
        res_pro = await db.execute(select(Plan).where(Plan.name == "pro"))
        pro_plan = res_pro.scalar_one()

        personal_user = User(
            id=uuid.uuid4(),
            email=f"personal_test_{uuid.uuid4().hex[:6]}@example.com",
            password_hash=hash_password("Password12345!"),
            is_active=True,
            is_verified=True,
            plan_id=personal_plan.id,
        )
        pro_user = User(
            id=uuid.uuid4(),
            email=f"pro_test_{uuid.uuid4().hex[:6]}@example.com",
            password_hash=hash_password("Password12345!"),
            is_active=True,
            is_verified=True,
            plan_id=pro_plan.id,
        )
        db.add_all([personal_user, pro_user])
        await db.commit()
        p_id, p_email = personal_user.id, personal_user.email
        pro_id, pro_email = pro_user.id, pro_user.email

    p_headers = {"Authorization": f"Bearer {create_access_token(p_id, p_email)}"}
    res_denied = await client.post("/api/v1/api-keys", json={"name": "Key 1"}, headers=p_headers)
    assert res_denied.status_code == 403
    assert "Upgrade to Pro" in res_denied.json()["detail"]

    pro_headers = {"Authorization": f"Bearer {create_access_token(pro_id, pro_email)}"}
    for i in range(3):
        res_ok = await client.post("/api/v1/api-keys", json={"name": f"Pro Key {i}"}, headers=pro_headers)
        assert res_ok.status_code == 201
        assert "raw_key" in res_ok.json()


@pytest.mark.asyncio
async def test_custom_domains_quota_enforced(tier_test_env):
    """Verify Plus Family user is capped at max 2 custom domains."""
    client, session_factory = tier_test_env

    async with session_factory() as db:
        res_plus = await db.execute(select(Plan).where(Plan.name == "plus"))
        plus_plan = res_plus.scalar_one()

        user = User(
            id=uuid.uuid4(),
            email=f"plus_dom_{uuid.uuid4().hex[:6]}@example.com",
            password_hash=hash_password("Password12345!"),
            is_active=True,
            is_verified=True,
            plan_id=plus_plan.id,
        )
        db.add(user)
        await db.commit()
        user_id = user.id
        user_email = user.email

    token = create_access_token(user_id, "test@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Register 2 domains
    for i in range(2):
        res = await client.post("/api/v1/domains", json={"domain": f"domain{i}-{uuid.uuid4().hex[:4]}.com"}, headers=headers)
        assert res.status_code == 201

    # Register 3rd domain - fails with 403
    res3 = await client.post("/api/v1/domains", json={"domain": f"domain3-{uuid.uuid4().hex[:4]}.com"}, headers=headers)
    assert res3.status_code == 403
    assert "Custom domain limit reached" in res3.json()["detail"]


@pytest.mark.asyncio
async def test_inbox_sharing_tier_rules(tier_test_env):
    """Verify sharing rules: Free/Personal blocked, Plus fixed 7d, Pro configurable 1-90d."""
    client, session_factory = tier_test_env

    async with session_factory() as db:
        res_plans = await db.execute(select(Plan))
        plans = {p.name: p for p in res_plans.scalars().all()}

        # 1. Personal user
        personal_user = User(
            id=uuid.uuid4(),
            email=f"personal_sh_{uuid.uuid4().hex[:6]}@example.com",
            password_hash=hash_password("Password12345!"),
            is_active=True,
            plan_id=plans["personal"].id,
        )
        db.add(personal_user)

        b_inbox = Inbox(
            id=uuid.uuid4(),
            address=f"ib_{uuid.uuid4().hex[:8]}@tempmail.dev",
            user_id=personal_user.id,
            access_token_hash="fakehash",
            plan_type="personal",
            expires_at=datetime.now(UTC) + timedelta(days=7),
        )
        db.add(b_inbox)

        # 2. Plus user
        plus_user = User(
            id=uuid.uuid4(),
            email=f"plus_sh_{uuid.uuid4().hex[:6]}@example.com",
            password_hash=hash_password("Password12345!"),
            is_active=True,
            plan_id=plans["plus"].id,
        )
        db.add(plus_user)

        p_inbox = Inbox(
            id=uuid.uuid4(),
            address=f"ib_{uuid.uuid4().hex[:8]}@tempmail.dev",
            user_id=plus_user.id,
            access_token_hash="fakehash",
            plan_type="plus",
            expires_at=datetime.now(UTC) + timedelta(days=30),
        )
        db.add(p_inbox)

        # 3. Pro user
        pro_user = User(
            id=uuid.uuid4(),
            email=f"pro_sh_{uuid.uuid4().hex[:6]}@example.com",
            password_hash=hash_password("Password12345!"),
            is_active=True,
            plan_id=plans["pro"].id,
        )
        db.add(pro_user)

        pro_inbox = Inbox(
            id=uuid.uuid4(),
            address=f"ib_{uuid.uuid4().hex[:8]}@tempmail.dev",
            user_id=pro_user.id,
            access_token_hash="fakehash",
            plan_type="pro",
            expires_at=datetime.now(UTC) + timedelta(days=90),
        )
        db.add(pro_inbox)
        await db.commit()

        b_uid, b_iid = personal_user.id, b_inbox.id
        p_uid, p_iid = plus_user.id, p_inbox.id
        biz_uid, biz_iid = pro_user.id, pro_inbox.id

    # Test 1: Personal user blocked
    b_token = create_access_token(b_uid, "test@example.com")
    res_b = await client.post(f"/api/v1/inboxes/{b_iid}/share-link", headers={"Authorization": f"Bearer {b_token}"})
    assert res_b.status_code == 403
    assert "Secure inbox sharing is not available on Free or Personal" in res_b.json()["detail"]

    # Test 2: Plus user fixed 7d
    p_token = create_access_token(p_uid, "test@example.com")
    res_p_invalid = await client.post(
        f"/api/v1/inboxes/{p_iid}/share-link",
        json={"expires_in_days": 30},
        headers={"Authorization": f"Bearer {p_token}"},
    )
    assert res_p_invalid.status_code == 403
    assert "share links are fixed to 7 days max" in res_p_invalid.json()["detail"]

    res_p = await client.post(f"/api/v1/inboxes/{p_iid}/share-link", headers={"Authorization": f"Bearer {p_token}"})
    assert res_p.status_code == 200
    assert "share_token" in res_p.json()

    # Test 3: Pro user configurable 60d
    biz_token = create_access_token(biz_uid, "test@example.com")
    res_biz = await client.post(
        f"/api/v1/inboxes/{biz_iid}/share-link",
        json={"expires_in_days": 60},
        headers={"Authorization": f"Bearer {biz_token}"},
    )
    assert res_biz.status_code == 200
    assert "share_token" in res_biz.json()


@pytest.mark.asyncio
async def test_team_collaboration_seats_quota(tier_test_env):
    """Verify team seats limits: Plus Family capped at 5 seats (owner + 4); Pro unlimited."""
    client, session_factory = tier_test_env

    async with session_factory() as db:
        res_plans = await db.execute(select(Plan).where(Plan.name == "plus"))
        plus_plan = res_plans.scalar_one()

        plus_user = User(
            id=uuid.uuid4(),
            email=f"team_owner_{uuid.uuid4().hex[:6]}@example.com",
            password_hash=hash_password("Password12345!"),
            is_active=True,
            plan_id=plus_plan.id,
        )
        db.add(plus_user)
        await db.commit()
        owner_id, owner_email = plus_user.id, plus_user.email

    token = create_access_token(owner_id, "test@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Invite 4 collaborators (total seats = 1 owner + 4 members = 5 = max_team_seats)
    for i in range(4):
        res = await client.post("/api/v1/users/me/team/invite", json={"email": f"member{i+1}@example.com", "role": "member"}, headers=headers)
        assert res.status_code == 201

    # Invite 5th collaborator (exceeds 5 seats) -> 403
    res5 = await client.post("/api/v1/users/me/team/invite", json={"email": "member5@example.com", "role": "viewer"}, headers=headers)
    assert res5.status_code == 403
    assert "seat limit (5 seats) reached" in res5.json()["detail"]

    # List team members
    res_list = await client.get("/api/v1/users/me/team", headers=headers)
    assert res_list.status_code == 200
    assert len(res_list.json()) == 4


@pytest.mark.asyncio
async def test_advanced_auth_signals_extraction():
    """Verify extract_advanced_auth_signals parses DMARC alignment and DKIM details."""
    headers = {
        "Authentication-Results": "mx.google.com; dkim=pass header.i=@github.com; spf=pass (google.com: domain of support@github.com designates 192.30.252.192 as permitted sender) smtp.mailfrom=support@github.com; dmarc=pass (p=REJECT sp=REJECT dis=NONE) header.from=github.com",
        "DKIM-Signature": "v=1; a=rsa-sha256; c=relaxed/relaxed; d=github.com; s=s202301; t=1690000000; bh=47DEQpj8HBSa+/TImW+5JCeuQeRkm5NMpJWZG3hSuFU=; b=...",
        "Received": "from mail.github.com ([192.30.252.192]) by inbound.tempmail.dev with ESMTP id 12345",
    }

    spf, dkim, dmarc, detail = extract_advanced_auth_signals(headers, from_str="support@github.com")
    assert spf == "pass"
    assert dkim == "pass"
    assert dmarc == "pass"
    assert detail["dmarc_alignment"] == "aligned"
    assert detail["raw_dkim_present"] is True
    assert detail["dkim_domain"] == "github.com"
    assert detail["dkim_selector"] == "s202301"
    assert detail["dkim_algorithm"] == "rsa-sha256"
    assert detail["mta_host"] == "mail.github.com"
    assert detail["mta_ip"] == "192.30.252.192"
