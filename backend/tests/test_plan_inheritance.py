"""
End-to-end Cumulative Plan Inheritance Verification:
  Free  ⊂  Personal  ⊂  Plus Family  ⊂  Pro Developer

Ensures every capability introduced in a lower tier remains strictly unlocked
and operational when a user enrolls in any higher tier.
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
from billing.stripe_client import PLAN_PRICING, plan_satisfies
from database import Base, get_db
from main import app
from models import Inbox, Message, Plan, User

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def inherit_env():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    import database
    import workers.email_processor
    orig_db_session = database.AsyncSessionLocal
    orig_worker_session = workers.email_processor.AsyncSessionLocal
    database.AsyncSessionLocal = session_factory
    workers.email_processor.AsyncSessionLocal = session_factory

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
                    price_usd_monthly=data["price_usd_monthly"],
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
    database.AsyncSessionLocal = orig_db_session
    workers.email_processor.AsyncSessionLocal = orig_worker_session
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


async def _make_user(session_factory, plan_name: str):
    async with session_factory() as db:
        plan = (await db.execute(select(Plan).where(Plan.name == plan_name))).scalar_one()
        email = f"inh_{plan_name}_{uuid.uuid4().hex[:6]}@example.com"
        user = User(
            id=uuid.uuid4(),
            email=email,
            password_hash=hash_password("Password12345!"),
            is_active=True,
            is_verified=True,
            plan_id=plan.id,
        )
        db.add(user)
        await db.commit()
        return user.id, email, create_access_token(user.id, email)


def test_plan_satisfies_hierarchy():
    assert plan_satisfies("free", "free") is True
    assert plan_satisfies("free", "personal") is False
    assert plan_satisfies("personal", "free") is True
    assert plan_satisfies("personal", "personal") is True
    assert plan_satisfies("personal", "plus") is False
    assert plan_satisfies("plus", "free") is True
    assert plan_satisfies("plus", "personal") is True
    assert plan_satisfies("plus", "plus") is True
    assert plan_satisfies("plus", "pro") is False
    assert plan_satisfies("pro", "free") is True
    assert plan_satisfies("pro", "personal") is True
    assert plan_satisfies("pro", "plus") is True
    assert plan_satisfies("pro", "pro") is True


@pytest.mark.asyncio
async def test_cumulative_feature_inheritance_across_all_paid_plans(inherit_env):
    """
    Verify:
    1. Personal includes all Free features + Personal features.
    2. Plus Family includes Free + Personal features + Plus Family features.
    3. Pro Developer includes Free + Personal + Plus Family + Pro Developer features.
    """
    client, session_factory = inherit_env

    for plan_name in ("personal", "plus", "pro"):
        uid, email, token = await _make_user(session_factory, plan_name)
        headers = {"Authorization": f"Bearer {token}"}

        # --- FREE tier capabilities inherited by all higher tiers ---
        # Verify plan features & limits strictly superset Free Plan defaults
        usage_res = await client.get("/api/v1/users/me/usage", headers=headers)
        assert usage_res.status_code == 200
        u_data = usage_res.json()
        assert u_data["features"]["masked_alias"] is True
        assert u_data["features"]["link_safety_pill"] is True
        assert u_data["features"]["qr_pairing"] is True
        assert u_data["max_inboxes"] >= 1
        assert u_data["retention_seconds"] >= 600

        # Guest/instant inbox flow, simulation, opaque +mask alias, extend, OTP, QR pair, EML export, star/read
        pub = await client.post("/api/v1/inboxes", json={})
        assert pub.status_code == 201
        pub_id, pub_tok = pub.json()["id"], pub.json()["access_token"]
        mask_pub = await client.post(
            f"/api/v1/inboxes/{pub_id}/masked-alias",
            json={"purpose": "signup"},
            headers={"Authorization": f"Bearer {pub_tok}"},
        )
        assert mask_pub.status_code == 200
        assert "+m_" in mask_pub.json()["masked_address"]
        ext_pub = await client.post(
            f"/api/v1/inboxes/{pub_id}/extend",
            headers={"Authorization": f"Bearer {pub_tok}"},
        )
        assert ext_pub.status_code == 200
        sim_pub = await client.post(f"/api/v1/inboxes/{pub_id}/simulate-email", json={})
        assert sim_pub.status_code == 200
        pair = await client.post(
            f"/api/v1/inboxes/{pub_id}/pair-token",
            headers={"Authorization": f"Bearer {pub_tok}"},
        )
        assert pair.status_code == 200

        # Claim guest inbox into account (Free ability to enroll/keep inbox up to plan quota)
        claimed = await client.post(
            "/api/v1/users/me/inboxes/claim",
            json={"inbox_id": pub_id, "inbox_access_token": pub_tok},
            headers=headers,
        )
        assert claimed.status_code == 200

        # --- PERSONAL tier capabilities inherited by Personal, Plus Family, and Pro ---
        # 1. Custom handle + Clean pool domain + Opaque +mask alias + Extend on private inbox
        custom = await client.post(
            "/api/v1/users/me/inboxes",
            json={"custom_alias": f"alias-{plan_name}", "domain": "shieldinbox.io"},
            headers=headers,
        )
        assert custom.status_code == 201
        priv_id = custom.json()["id"]

        priv_mask = await client.post(
            f"/api/v1/inboxes/{priv_id}/masked-alias",
            json={"purpose": "bank"},
            headers=headers,
        )
        assert priv_mask.status_code == 200 and "+m_" in priv_mask.json()["masked_address"]
        priv_pair = await client.post(f"/api/v1/inboxes/{priv_id}/pair-token", headers=headers)
        assert priv_pair.status_code == 200
        priv_extend = await client.post(f"/api/v1/inboxes/{priv_id}/extend", headers=headers)
        assert priv_extend.status_code == 200

        # 2. Private subdomain + self-forwarding
        shield = await client.patch(
            "/api/v1/users/me/privacy-shield",
            json={"alias_subdomain": f"sub{plan_name}", "forwarding_enabled": True},
            headers=headers,
        )
        assert shield.status_code == 200
        assert shield.json()["subdomain_unlocked"] is True
        assert shield.json()["clean_pool_unlocked"] is True
        assert shield.json()["forwarding_unlocked"] is True

        # 3. Kill-switch pause & resume + Smart OTP feed
        ctrl = await client.patch(
            f"/api/v1/users/me/inboxes/{priv_id}/controls",
            json={"is_paused": True, "forwarding_enabled": True},
            headers=headers,
        )
        assert ctrl.status_code == 200
        assert (await client.patch(f"/api/v1/users/me/inboxes/{priv_id}/controls", json={"is_paused": False}, headers=headers)).status_code == 200
        assert (await client.get("/api/v1/users/otp-feed", headers=headers)).status_code == 200

        # 4. Simulate inbound (via opaque +m_ masked address) + Link-Safety + Strip Pixels + Headers + EML + Star/Read + Pin + Where-Used + Rules
        sim_priv = await client.post(
            f"/api/v1/inboxes/{priv_id}/simulate-email",
            json={"recipient_address": priv_mask.json()["masked_address"]},
        )
        assert sim_priv.status_code == 200
        msgs = (await client.get(f"/api/v1/inboxes/{priv_id}/messages", headers=headers)).json()
        assert len(msgs) == 1
        assert msgs[0]["tracking_pixels_stripped"] >= 1
        assert msgs[0]["otp_detected"] is True
        msg_id = msgs[0]["id"]
        msg_detail = (await client.get(f"/api/v1/messages/{msg_id}", headers=headers)).json()
        assert "link_safety" in (msg_detail.get("structured_cards") or {})
        assert msg_detail.get("raw_headers") is not None
        assert (await client.get(f"/api/v1/messages/{msg_id}/export", headers=headers)).status_code == 200
        assert (await client.patch(f"/api/v1/messages/{msg_id}/star", headers=headers)).status_code == 200
        pin_res = await client.patch(f"/api/v1/messages/{msg_id}/pin", headers=headers)
        assert pin_res.status_code == 200 and pin_res.json()["is_pinned"] is True
        where_res = await client.get("/api/v1/users/me/where-used", headers=headers)
        assert where_res.status_code == 200 and len(where_res.json()) >= 1
        rule_res = await client.post(
            "/api/v1/users/me/rules",
            json={"name": f"Tag {plan_name}", "match_field": "subject", "match_value": "code", "action": "auto_tag", "action_tag": "otp"},
            headers=headers,
        )
        assert rule_res.status_code == 201
        pool_res = await client.get("/api/v1/domains/clean-pool", headers=headers)
        assert pool_res.status_code == 200 and len(pool_res.json()) >= 1
        assert "health_status" in pool_res.json()[0]

        # 5. Grace Vault Recovery on expired Free guest inbox inherited across Personal, Plus Family, Pro
        async with session_factory() as db:
            vault_ib = Inbox(
                id=uuid.uuid4(),
                address=f"vault_{plan_name}_{uuid.uuid4().hex[:6]}@mail.example.com",
                access_token_hash="vault_hash_fixed",
                plan_type="free",
                status="grace_vault",
                region="in-1",
                expires_at=datetime.now(UTC) - timedelta(minutes=5),
                grace_expires_at=datetime.now(UTC) + timedelta(hours=20),
            )
            import hashlib
            raw_v_tok = f"vtok_{uuid.uuid4().hex}"
            vault_ib.access_token_hash = hashlib.sha256(raw_v_tok.encode()).hexdigest()
            db.add(vault_ib)
            await db.commit()
            vault_ib_id = str(vault_ib.id)
        vault_claim = await client.post(
            "/api/v1/users/me/inboxes/claim",
            json={"inbox_id": vault_ib_id, "inbox_access_token": raw_v_tok},
            headers=headers,
        )
        assert vault_claim.status_code == 200 and vault_claim.json()["status"] == "active"

        # --- PLUS FAMILY capabilities inherited by Plus Family and Pro (403 on Personal) ---
        intel_res = await client.get("/api/v1/users/email-intelligence", headers=headers)
        sum_res = await client.post(f"/api/v1/messages/{msg_id}/summarize", headers=headers)
        tag_res = await client.patch(f"/api/v1/messages/{msg_id}/tags", json={"tags": ["receipt"]}, headers=headers)
        dom_res = await client.post("/api/v1/domains", json={"domain": f"family-{plan_name}.com"}, headers=headers)
        team_res = await client.post("/api/v1/users/me/team/invite", json={"email": f"kid-{plan_name}@example.com", "role": "member"}, headers=headers)
        share_res = await client.post(f"/api/v1/inboxes/{priv_id}/share-link", headers=headers)
        cards_res = await client.get("/api/v1/users/me/household-cards", headers=headers)
        folder_res = await client.post("/api/v1/users/me/folders", json={"name": f"Family Bills {plan_name}"}, headers=headers)
        bridge_res = await client.post("/api/v1/users/me/chat-bridges", json={"provider": "telegram", "label": "Fam", "webhook_url": "https://api.telegram.org/bot1/send"}, headers=headers)
        digest_res = await client.get("/api/v1/users/me/newsletter-digest", headers=headers)
        sms_res = await client.post("/api/v1/users/me/sms-bridges", json={"name": "Phone"}, headers=headers)

        if plan_name in ("plus", "pro"):
            assert intel_res.status_code == 200
            assert sum_res.status_code == 200
            assert tag_res.status_code == 200
            assert dom_res.status_code == 201
            assert team_res.status_code == 201
            assert share_res.status_code == 200
            assert cards_res.status_code == 200
            assert folder_res.status_code == 201
            assert bridge_res.status_code == 201
            assert digest_res.status_code == 200
            assert sms_res.status_code == 201
        else:
            assert intel_res.status_code == 403
            assert sum_res.status_code == 403
            assert tag_res.status_code == 403
            assert dom_res.status_code == 403
            assert team_res.status_code == 403
            assert share_res.status_code == 403
            assert cards_res.status_code == 403
            assert folder_res.status_code == 403
            assert bridge_res.status_code == 403
            assert digest_res.status_code == 403
            assert sms_res.status_code == 403

        # --- PRO DEVELOPER exclusive capabilities (403 on Personal & Plus Family) ---
        key_res = await client.post("/api/v1/api-keys", json={"name": f"k-{plan_name}"}, headers=headers)
        wh_res = await client.post("/api/v1/webhooks", json={"url": "https://example.com/wh", "events": ["message.received"]}, headers=headers)
        wh_events_res = await client.get("/api/v1/webhooks/events", headers=headers)
        audit_res = await client.get("/api/v1/users/me/audit-logs", headers=headers)
        wait_res = await client.get(f"/api/v1/inboxes/{priv_id}/messages/wait?timeout_seconds=0.5", headers=headers)
        inj_res = await client.post(
            f"/api/v1/inboxes/{priv_id}/inject",
            json={"sender": "ci@dev.io", "subject": "CI Token", "body_text": "Token: XYZ-991"},
            headers=headers,
        )
        match_res = await client.post(
            f"/api/v1/messages/{msg_id}/match",
            json={"pattern": r"G-\d{6}"},
            headers=headers,
        )
        extract_res = await client.post(
            f"/api/v1/messages/{msg_id}/extract",
            json={"fields_spec": {"otp": r"G-\d{6}"}},
            headers=headers,
        )
        qa_audit_res = await client.get(f"/api/v1/messages/{msg_id}/qa-audit", headers=headers)
        extractor_res = await client.post(
            "/api/v1/users/me/extractors",
            json={"name": f"Schema {plan_name}", "fields_spec": {"code": r"\d{6}"}},
            headers=headers,
        )
        portal_res = await client.post(
            "/api/v1/users/me/qa-portals",
            json={"title": f"QA Hub {plan_name}", "inbox_ids": [priv_id], "expires_in_days": 7},
            headers=headers,
        )
        sink_res = await client.get("/api/v1/users/me/staging-sink", headers=headers)
        cfg_share_res = await client.post(
            f"/api/v1/inboxes/{priv_id}/share-link",
            json={"expires_in_days": 30},
            headers=headers,
        )
        ticket_res = await client.post(
            "/api/v1/users/me/support-tickets",
            json={"topic": "SLA Check", "message": "Verify tier support routing end-to-end"},
            headers=headers,
        )
        assert ticket_res.status_code == 201

        if plan_name == "pro":
            assert key_res.status_code == 201
            assert wh_res.status_code == 201
            assert wh_events_res.status_code == 200
            assert audit_res.status_code == 200
            assert wait_res.status_code == 200
            assert inj_res.status_code == 201
            assert match_res.status_code == 200
            assert extract_res.status_code == 200
            assert qa_audit_res.status_code == 200
            assert extractor_res.status_code == 201
            assert portal_res.status_code == 201
            assert sink_res.status_code == 200
            assert cfg_share_res.status_code == 200
            assert ticket_res.json()["priority"] == "vip_1h"
        else:
            assert key_res.status_code == 403
            assert wh_res.status_code == 403
            assert wh_events_res.status_code == 403
            assert audit_res.status_code == 403
            assert wait_res.status_code == 403
            assert inj_res.status_code == 403
            assert match_res.status_code == 403
            assert extract_res.status_code == 403
            assert qa_audit_res.status_code == 403
            assert extractor_res.status_code == 403
            assert portal_res.status_code == 403
            assert sink_res.status_code == 403
            assert cfg_share_res.status_code == 403
            expected_prio = "priority_24h" if plan_name == "plus" else "standard"
            assert ticket_res.json()["priority"] == expected_prio
