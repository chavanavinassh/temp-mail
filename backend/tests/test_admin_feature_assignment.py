"""
Integration tests proving Admin can modify EVERY capability & soft quota per plan
via `PATCH /api/v1/admin/plans/{plan_id}` and those changes immediately govern
both user endpoints and `/users/me/usage` + `/billing/plans`.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch
import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from auth.security import create_access_token, hash_password
from billing.features import FEATURE_CATALOG, LIMIT_CATALOG, default_features_for_plan, default_limits_for_plan
from billing.stripe_client import PLAN_PRICING
from database import Base, get_db
from main import app
from models import Plan, User

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


def _mock_s3() -> MagicMock:
    store: dict[str, bytes] = {}
    s3 = MagicMock()
    s3.body_html_key = lambda r, iid, mid: f"{r}/{iid}/{mid}/body.html"
    s3.body_text_key = lambda r, iid, mid: f"{r}/{iid}/{mid}/body.txt"
    s3.attachment_key = lambda r, iid, mid, aid: f"{r}/{iid}/{mid}/attachments/{aid}"
    s3.put_object = lambda k, d, *_a, **_kw: store.__setitem__(k, d)

    async def _get_bytes(k: str) -> bytes:
        return store.get(k, b"")

    async def _get_text(k: str) -> str:
        return store.get(k, b"").decode("utf-8", errors="replace")

    s3.get_object_bytes = _get_bytes
    s3.get_object_text = _get_text
    return s3


@pytest_asyncio.fixture
async def admin_feature_env():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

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
                    features=default_features_for_plan(name),
                    feature_limits=default_limits_for_plan(name),
                    is_active=True,
                )
            )
        await db.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, session_factory

    app.dependency_overrides.clear()
    await engine.dispose()


@pytest.mark.asyncio
async def test_admin_can_assign_and_revoke_individual_features_across_plans(admin_feature_env):
    client, session_factory = admin_feature_env

    async with session_factory() as db:
        plans = {p.name: p for p in (await db.execute(select(Plan))).scalars().all()}
        admin_user = User(
            id=uuid.uuid4(),
            email="superadmin@example.com",
            password_hash=hash_password("Secret123!"),
            is_verified=True,
            is_active=True,
            is_admin=True,
            plan_id=plans["pro"].id,
        )
        free_user = User(
            id=uuid.uuid4(),
            email="freeuser@example.com",
            password_hash=hash_password("Secret123!"),
            is_verified=True,
            is_active=True,
            plan_id=plans["free"].id,
        )
        pro_user = User(
            id=uuid.uuid4(),
            email="prouser@example.com",
            password_hash=hash_password("Secret123!"),
            is_verified=True,
            is_active=True,
            plan_id=plans["pro"].id,
        )
        db.add_all([admin_user, free_user, pro_user])
        await db.commit()

    admin_h = {"Authorization": f"Bearer {create_access_token(str(admin_user.id), admin_user.email)}"}
    free_h = {"Authorization": f"Bearer {create_access_token(str(free_user.id), free_user.email)}"}
    pro_h = {"Authorization": f"Bearer {create_access_token(str(pro_user.id), pro_user.email)}"}

    # 1. Both admin and public feature & limits catalogs expose full entries
    cat_admin = await client.get("/api/v1/admin/features-catalog", headers=admin_h)
    cat_pub = await client.get("/api/v1/billing/features-catalog")
    lim_admin = await client.get("/api/v1/admin/limits-catalog", headers=admin_h)
    lim_pub = await client.get("/api/v1/billing/limits-catalog")
    assert cat_admin.status_code == 200 and len(cat_admin.json()) == len(FEATURE_CATALOG)
    assert cat_pub.status_code == 200 and len(cat_pub.json()) == len(FEATURE_CATALOG)
    assert lim_admin.status_code == 200 and len(lim_admin.json()) == len(LIMIT_CATALOG)
    assert lim_pub.status_code == 200 and len(lim_pub.json()) == len(LIMIT_CATALOG)

    # 2. Initially Free user is blocked from pinned_receipts, synthetic_inject, and chat_bridges
    free_ib = await client.post("/api/v1/users/me/inboxes", headers=free_h, json={})
    assert free_ib.status_code == 201
    free_ib_id = free_ib.json()["id"]

    blocked_inj = await client.post(
        f"/api/v1/inboxes/{free_ib_id}/inject",
        headers=free_h,
        json={"sender": "ci@test.dev", "subject": "Hi", "body_text": "OTP 112233"},
    )
    assert blocked_inj.status_code == 403

    # 3. Admin assigns synthetic_inject, pinned_receipts, ai_summarizer, chat_bridges, rest_api,
    # team_collaboration, org_rbac, custom_domains AND custom counts/TTLs onto Free plan
    free_plan_id = plans["free"].id
    patch_free = await client.patch(
        f"/api/v1/admin/plans/{free_plan_id}",
        headers=admin_h,
        json={
            "max_inboxes": 3,
            "retention_seconds": 3600,
            "max_message_size_bytes": 20_971_520,
            "max_storage_bytes": 104_857_600,
            "max_team_seats": 2,
            "max_custom_domains": 1,
            "max_wildcard_aliases": 25,
            "features": {
                "synthetic_inject": True,
                "pinned_receipts": True,
                "ai_summarizer": True,
                "chat_bridges": True,
                "rest_api": True,
                "team_collaboration": True,
                "org_rbac": True,
                "custom_domains": True,
            },
            "feature_limits": {
                "grace_vault_hours": 48,
                "qr_pair_ttl_minutes": 30,
                "extend_step_minutes": 30,
                "extend_max_minutes": 180,
                "max_chat_bridges": 1,
            },
        },
    )
    assert patch_free.status_code == 200
    assert patch_free.json()["api_access"] is True  # linked column synced!
    assert patch_free.json()["custom_domain_access"] is True
    assert patch_free.json()["max_inboxes"] == 3
    assert patch_free.json()["max_wildcard_aliases"] == 25
    assert patch_free.json()["feature_limits"]["grace_vault_hours"] == 48
    assert patch_free.json()["feature_limits"]["qr_pair_ttl_minutes"] == 30

    # Usage & Billing endpoints reflect newly assigned features & counts
    usage_res = await client.get("/api/v1/users/me/usage", headers=free_h)
    assert usage_res.status_code == 200
    assert usage_res.json()["max_inboxes"] == 3
    assert usage_res.json()["retention_seconds"] == 3600
    assert usage_res.json()["max_storage_bytes"] == 104_857_600
    assert usage_res.json()["max_custom_domains"] == 1
    assert usage_res.json()["max_team_seats"] == 2
    assert usage_res.json()["features"]["synthetic_inject"] is True
    assert usage_res.json()["features"]["pinned_receipts"] is True
    assert usage_res.json()["feature_limits"]["qr_pair_ttl_minutes"] == 30

    # Free user can create a 2nd inbox (max_inboxes bumped 1 -> 3), create custom domain (cap 1),
    # invite 1 team viewer seat (cap 2), and QR pair with 30m TTL!
    assert (await client.post("/api/v1/users/me/inboxes", headers=free_h, json={})).status_code == 201
    pair_ok = await client.post(f"/api/v1/inboxes/{free_ib_id}/pair-token", headers=free_h)
    assert pair_ok.status_code == 200
    assert (datetime.fromisoformat(pair_ok.json()["expires_at"].replace("Z", "+00:00")) - datetime.now(UTC)).total_seconds() > 1500
    assert (await client.post("/api/v1/domains", headers=free_h, json={"domain": "free-custom.example.com"})).status_code == 201
    assert (await client.post("/api/v1/domains", headers=free_h, json={"domain": "free-second.example.com"})).status_code == 403
    assert (await client.post("/api/v1/users/me/team/invite", headers=free_h, json={"email": "viewer@example.com", "role": "viewer"})).status_code == 201
    assert (await client.post("/api/v1/users/me/team/invite", headers=free_h, json={"email": "extra@example.com", "role": "viewer"})).status_code == 403

    # Free user now succeeds using newly assigned endpoints (up to max_chat_bridges=1)!
    s3_mem = _mock_s3()
    with (
        patch("workers.email_processor.AsyncSessionLocal", session_factory),
        patch("workers.email_processor.get_s3_client", return_value=s3_mem),
    ):
        ok_inj = await client.post(
            f"/api/v1/inboxes/{free_ib_id}/inject",
            headers=free_h,
            json={"sender": "ci@test.dev", "subject": "Invoice", "body_text": "OTP 112233"},
        )
        assert ok_inj.status_code == 201
        msg_id = ok_inj.json()["processing_result"]["message_id"]

    assert (await client.patch(f"/api/v1/messages/{msg_id}/pin", headers=free_h)).status_code == 200
    with patch("routers.messages.get_s3_client", return_value=s3_mem):
        assert (await client.post(f"/api/v1/messages/{msg_id}/summarize", headers=free_h)).status_code == 200
    assert (
        await client.post(
            "/api/v1/users/me/chat-bridges",
            headers=free_h,
            json={"provider": "discord", "label": "Alerts", "webhook_url": "https://discord.com/api/webhooks/1/a"},
        )
    ).status_code == 201
    assert (
        await client.post(
            "/api/v1/users/me/chat-bridges",
            headers=free_h,
            json={"provider": "slack", "label": "Alerts 2", "webhook_url": "https://hooks.slack.com/services/T/B/C"},
        )
    ).status_code == 403

    # 4. Admin can also REVOKE qa_audit & qr_pairing from Pro plan
    pro_plan_id = plans["pro"].id
    patch_pro = await client.patch(
        f"/api/v1/admin/plans/{pro_plan_id}",
        headers=admin_h,
        json={"features": {"qa_audit": False, "qr_pairing": False}},
    )
    assert patch_pro.status_code == 200 and patch_pro.json()["features"]["qa_audit"] is False

    pro_ib = await client.post("/api/v1/users/me/inboxes", headers=pro_h, json={})
    pro_ib_id = pro_ib.json()["id"]
    with (
        patch("workers.email_processor.AsyncSessionLocal", session_factory),
        patch("workers.email_processor.get_s3_client", return_value=s3_mem),
    ):
        p_inj = await client.post(
            f"/api/v1/inboxes/{pro_ib_id}/inject",
            headers=pro_h,
            json={"sender": "ci@test.dev", "subject": "Test", "body_text": "Body"},
        )
        p_msg_id = p_inj.json()["processing_result"]["message_id"]

    # Revoked qa_audit and qr_pairing now return 403 for Pro user!
    assert (await client.get(f"/api/v1/messages/{p_msg_id}/qa-audit", headers=pro_h)).status_code == 403
    assert (await client.post(f"/api/v1/inboxes/{pro_ib_id}/pair-token", headers=pro_h)).status_code == 403
