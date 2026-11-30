"""
Comprehensive integration & unit test suite covering every locked plan feature
and hardening fix across Free, Personal, Plus Family, and Pro Developer.
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from unittest.mock import AsyncMock, MagicMock, patch
import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from auth.security import create_access_token, hash_password
from billing.stripe_client import PLAN_PRICING
from database import Base, get_db
from main import app
from models import (
    Attachment,
    Domain,
    EmailFailureLog,
    Inbox,
    Message,
    Plan,
    User,
    WebhookEndpoint,
    WebhookEvent,
)
from rate_limiter import check_api_rate_limit
from security.email_intelligence import (
    analyze_inbound_links_and_trust,
    extract_household_cards,
    match_body_regex,
    run_qa_audit,
)
from services.chat_bridge_service import build_chat_payload
from smtp.staging_sink import handle_staging_smtp_session
from workers.email_processor import _async_process
from workers.expiry_worker import _async_cleanup

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


def _mock_s3() -> MagicMock:
    store: dict[str, bytes] = {}
    s3 = MagicMock()
    s3.body_html_key = lambda region, inbox_id, msg_id: f"{region}/{inbox_id}/{msg_id}/body.html"
    s3.body_text_key = lambda region, inbox_id, msg_id: f"{region}/{inbox_id}/{msg_id}/body.txt"
    s3.attachment_key = (
        lambda region, inbox_id, msg_id, att_id: f"{region}/{inbox_id}/{msg_id}/attachments/{att_id}"
    )
    s3.put_object = lambda key, data, *_args, **_kw: store.__setitem__(key, data)
    s3.get_object = lambda key: store.get(key, b"%PDF-1.4 sample")

    async def _get_bytes(key: str) -> bytes:
        return store.get(key, b"%PDF-1.4 sample")

    async def _get_text(key: str) -> str:
        return store.get(key, b"").decode("utf-8", errors="replace")

    s3.get_object_bytes = _get_bytes
    s3.get_object_text = _get_text
    s3.delete_objects_by_prefix = lambda prefix: len([store.pop(k) for k in list(store) if k.startswith(prefix)])
    return s3


@pytest_asyncio.fixture
async def roadmap_env():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    default_domain_id = uuid.uuid4()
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
        await db.flush()
        db.add(
            Domain(
                id=default_domain_id,
                domain="mail.example.com",
                is_verified=True,
                is_system_domain=True,
                region="global",
                health_status="healthy",
            )
        )
        await db.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, session_factory, default_domain_id

    app.dependency_overrides.clear()
    await engine.dispose()


async def _create_user_with_plan(session_factory, plan_name: str, email: str) -> tuple[User, str]:
    async with session_factory() as db:
        plan = (await db.execute(select(Plan).where(Plan.name == plan_name))).scalar_one()
        user = User(
            id=uuid.uuid4(),
            email=email,
            password_hash=hash_password("Secret123!"),
            is_verified=True,
            is_active=True,
            plan_id=plan.id,
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
        token = create_access_token(str(user.id), user.email)
        return user, token


# ---------------------------------------------------------------------------
# 1. FREE PLAN: Masked Alias, Link Safety, Guest Bypass Closure, 10MB, Grace Vault
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_free_masked_alias_and_anonymous_guest_bypass_closed(roadmap_env):
    client, session_factory, _ = roadmap_env

    # Create anonymous guest inbox
    res = await client.post("/api/v1/inboxes", json={"region": "global"})
    assert res.status_code == 201
    inbox_data = res.json()
    inbox_id = inbox_data["id"]
    inbox_token = inbox_data["access_token"]

    # Free user can generate opaque +mask alias
    mask_res = await client.post(
        f"/api/v1/inboxes/{inbox_id}/masked-alias",
        headers={"Authorization": f"Bearer {inbox_token}"},
        json={"hint": "shopping"},
    )
    assert mask_res.status_code == 200
    mask_json = mask_res.json()
    assert "+m_" in mask_json["masked_address"]
    assert mask_json["masked_address"].endswith("@" + inbox_data["address"].split("@")[1])

    # Anonymous guest bypass CLOSED for waitForEmail & share-link
    wait_res = await client.get(
        f"/api/v1/inboxes/{inbox_id}/messages/wait?timeout_seconds=1",
        headers={"Authorization": f"Bearer {inbox_token}"},
    )
    assert wait_res.status_code == 403

    share_res = await client.post(
        f"/api/v1/inboxes/{inbox_id}/share-link",
        headers={"Authorization": f"Bearer {inbox_token}"},
        json={"expires_in_days": 7},
    )
    assert share_res.status_code == 403

    # Seed a message directly & confirm guest cannot use paid summarize/tags
    async with session_factory() as db:
        msg = Message(
            id=uuid.uuid4(),
            inbox_id=uuid.UUID(inbox_id),
            from_address="noreply@shop.example",
            subject="Guest mail",
            received_at=datetime.now(UTC),
            expires_at=datetime.now(UTC) + timedelta(minutes=10),
        )
        db.add(msg)
        await db.commit()
        msg_id = str(msg.id)

    sum_res = await client.post(
        f"/api/v1/messages/{msg_id}/summarize",
        headers={"Authorization": f"Bearer {inbox_token}"},
    )
    assert sum_res.status_code == 403

    tag_res = await client.patch(
        f"/api/v1/messages/{msg_id}/tags",
        headers={"Authorization": f"Bearer {inbox_token}"},
        json={"tags": ["paid-only"]},
    )
    assert tag_res.status_code == 403


def test_inbound_link_safety_trust_pill_and_household_cards():
    safety = analyze_inbound_links_and_trust(
        html_content=(
            '<p>Sign in: <a href="http://198.51.100.42/login">https://bank.example.com</a>'
            ' <a href="https://xn--pypal-4ve.com/verify">Verify</a></p>'
        ),
        plain_text="",
        spf_status="fail",
        dkim_status="none",
        dmarc_status="none",
        is_suspicious_phishing=True,
    )
    assert safety["auth_trust_pill"] == "caution"
    assert safety["link_count"] >= 2
    assert len(safety["link_warnings"]) >= 2

    cards = extract_household_cards(
        subject="Your Acme Cloud order receipt #ORD-9910",
        body_text=(
            "Total charged: $49.99. Your free trial ends in 3 days. "
            "Your package shipped! Tracking 1Z9999999999999999."
        ),
        html_content='<a href="https://track.ups.com/Track?num=1Z999">Track package</a>',
        from_str="billing@acmecloud.com",
    )
    assert cards["receipt"] is not None
    assert cards["receipt"]["amount"] == "49.99"
    assert cards["package"] is not None
    assert cards["subscription_trial"] is not None


@pytest.mark.asyncio
async def test_free_grace_vault_24h_freeze_and_personal_claim_rescue(roadmap_env):
    client, session_factory, _ = roadmap_env
    _, personal_token = await _create_user_with_plan(session_factory, "personal", "rescue@example.com")

    now = datetime.now(UTC)
    create_res = await client.post("/api/v1/inboxes", json={"region": "global"})
    assert create_res.status_code == 201
    guest_inbox_id = uuid.UUID(create_res.json()["id"])
    guest_token = create_res.json()["access_token"]

    async with session_factory() as db:
        inbox = await db.get(Inbox, guest_inbox_id)
        assert inbox is not None
        inbox.expires_at = now - timedelta(minutes=2)
        inbox.grace_expires_at = now + timedelta(hours=24)
        await db.commit()

    with (
        patch("workers.expiry_worker.AsyncSessionLocal", session_factory),
        patch("workers.expiry_worker.get_s3_client", return_value=_mock_s3()),
    ):
        stats = await _async_cleanup()
        assert stats["vaulted"] == 1

    async with session_factory() as db:
        saved = await db.get(Inbox, guest_inbox_id)
        assert saved is not None
        assert saved.status == "grace_vault"

    # Personal user claims Grace Vault inbox via /users/me/inboxes/claim
    claim_res = await client.post(
        "/api/v1/users/me/inboxes/claim",
        headers={"Authorization": f"Bearer {personal_token}"},
        json={"inbox_id": str(guest_inbox_id), "inbox_access_token": guest_token},
    )
    assert claim_res.status_code == 200
    assert claim_res.json()["status"] == "active"
    assert claim_res.json()["id"] == str(guest_inbox_id)


@pytest.mark.asyncio
async def test_per_plan_message_size_enforcement_free_10mb_and_plus_50mb(roadmap_env):
    _, session_factory, _ = roadmap_env
    free_user, _ = await _create_user_with_plan(session_factory, "free", "f10mb@example.com")
    plus_user, _ = await _create_user_with_plan(session_factory, "plus", "p50mb@example.com")

    async with session_factory() as db:
        free_inbox = Inbox(
            id=uuid.uuid4(),
            user_id=free_user.id,
            address="free10@mail.example.com",
            access_token_hash="h_free",
            plan_type="free",
            status="active",
            expires_at=datetime.now(UTC) + timedelta(minutes=10),
        )
        plus_inbox = Inbox(
            id=uuid.uuid4(),
            user_id=plus_user.id,
            address="plus50@mail.example.com",
            access_token_hash="h_plus",
            plan_type="plus",
            status="active",
            expires_at=datetime.now(UTC) + timedelta(days=30),
        )
        db.add_all([free_inbox, plus_inbox])
        await db.commit()

    big_12mb = b"Subject: Big\r\nFrom: a@b.com\r\nTo: free10@mail.example.com\r\n\r\n" + (b"X" * (12 * 1024 * 1024))
    with (
        patch("workers.email_processor.AsyncSessionLocal", session_factory),
        patch("workers.email_processor.get_s3_client", return_value=_mock_s3()),
        patch("workers.email_processor.redis_async", None, create=True),
    ):
        res_free = await _async_process(big_12mb, "free10@mail.example.com")
        assert res_free["status"] == "rejected"
        assert res_free["reason"] == "size_exceeded"

        # 12 MB succeeds on Plus (50 MB cap)
        res_plus = await _async_process(big_12mb, "plus50@mail.example.com")
        assert res_plus["status"] == "processed"

    async with session_factory() as db:
        logs = (await db.execute(select(EmailFailureLog))).scalars().all()
        assert any(log.reason == "size_exceeded" for log in logs)


# ---------------------------------------------------------------------------
# 2. PERSONAL PLAN: Pinning TTL Exemption, Where-Used, Preview, Rules
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_personal_pinning_ttl_exemption_where_used_rules_and_preview(roadmap_env):
    client, session_factory, _ = roadmap_env
    _, token = await _create_user_with_plan(session_factory, "personal", "personal@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    ib_res = await client.post("/api/v1/users/me/inboxes", headers=headers, json={"custom_alias": "mybank"})
    assert ib_res.status_code == 201
    inbox_addr = ib_res.json()["address"]

    rule_res = await client.post(
        "/api/v1/users/me/rules",
        headers=headers,
        json={"name": "Tag Bank", "match_field": "from", "match_value": "chase.com", "action": "auto_tag", "action_tag": "receipts"},
    )
    assert rule_res.status_code == 201

    msg = EmailMessage()
    msg["From"] = "alerts@chase.com"
    msg["To"] = inbox_addr
    msg["Subject"] = "Statement ready"
    msg["Authentication-Results"] = "mx.tempmail; spf=pass; dkim=pass; dmarc=pass"
    msg.set_content("Your Chase statement is $120.00.")

    with (
        patch("workers.email_processor.AsyncSessionLocal", session_factory),
        patch("workers.email_processor.get_s3_client", return_value=_mock_s3()),
    ):
        proc = await _async_process(msg.as_bytes(), inbox_addr)
        assert proc["status"] == "processed"
        msg_id = proc["message_id"]

    # Where-Used ledger & mute toggle
    wu_res = await client.get("/api/v1/users/me/where-used", headers=headers)
    assert wu_res.status_code == 200
    entries = wu_res.json()
    assert len(entries) == 1
    assert entries[0]["sender_domain"] == "chase.com"
    mute_res = await client.patch(f"/api/v1/users/me/where-used/{entries[0]['id']}", headers=headers, json={"is_muted": True})
    assert mute_res.status_code == 200 and mute_res.json()["is_muted"] is True

    # Pin the receipt & verify expiry_worker exempts message TTL purge
    pin_res = await client.patch(f"/api/v1/messages/{msg_id}/pin", headers=headers)
    assert pin_res.status_code == 200 and pin_res.json()["is_pinned"] is True

    async with session_factory() as db:
        db_msg = await db.get(Message, uuid.UUID(msg_id))
        assert db_msg is not None
        assert "receipts" in (db_msg.tags or [])
        assert db_msg.raw_headers.get("From") == "alerts@chase.com"
        db_msg.expires_at = datetime.now(UTC) - timedelta(hours=1)
        att = Attachment(
            id=uuid.uuid4(),
            message_id=db_msg.id,
            original_filename="invoice.pdf",
            content_type="application/pdf",
            size_bytes=12,
            object_key="attachments/fake/invoice.pdf",
            is_quarantined=False,
        )
        db.add(att)
        await db.commit()
        att_id = str(att.id)

    with (
        patch("workers.expiry_worker.AsyncSessionLocal", session_factory),
        patch("workers.expiry_worker.get_s3_client", return_value=_mock_s3()),
    ):
        await _async_cleanup()

    async with session_factory() as db:
        still_there = await db.get(Message, uuid.UUID(msg_id))
        assert still_there is not None

    # Sandboxed attachment preview works for Personal+
    s3_mem = _mock_s3()
    s3_mem.put_object("attachments/fake/invoice.pdf", b"%PDF-1.4 fake")
    with patch("routers.messages.get_s3_client", return_value=s3_mem):
        prev_res = await client.get(f"/api/v1/attachments/{att_id}/preview", headers=headers)
        assert prev_res.status_code == 200
        assert prev_res.headers.get("x-content-type-options") == "nosniff"
        assert "sandbox" in prev_res.headers.get("content-security-policy", "")


# ---------------------------------------------------------------------------
# 3. PLUS FAMILY: PIN Share, RBAC Folders, Chat Bridges, Digest, Attachment Search, SMS Bridge
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_plus_family_pin_share_rbac_folders_digest_sms_and_search(roadmap_env):
    client, session_factory, _ = roadmap_env
    _, owner_token = await _create_user_with_plan(session_factory, "plus", "family-owner@example.com")
    owner_h = {"Authorization": f"Bearer {owner_token}"}

    # Invite member BEFORE account exists (pending), then create account and accept-invite!
    inv = await client.post("/api/v1/users/me/team/invite", headers=owner_h, json={"email": "kid-viewer@example.com", "role": "viewer"})
    assert inv.status_code == 201 and inv.json()["status"] == "pending"
    invite_token = inv.json()["invite_token"]

    _, viewer_token = await _create_user_with_plan(session_factory, "free", "kid-viewer@example.com")
    viewer_h = {"Authorization": f"Bearer {viewer_token}"}

    acc = await client.post("/api/v1/users/me/team/accept-invite", headers=viewer_h, json={"invite_token": invite_token})
    assert acc.status_code == 200 and acc.json()["status"] == "active"

    # Create shared folder + shared inbox
    fol = await client.post("/api/v1/users/me/folders", headers=owner_h, json={"name": "Bills", "is_shared": True})
    assert fol.status_code == 201
    folder_id = fol.json()["id"]

    ib = await client.post("/api/v1/users/me/inboxes", headers=owner_h, json={"custom_alias": "homebills", "folder_id": folder_id, "is_shared_with_team": True})
    assert ib.status_code == 201
    inbox_id = ib.json()["id"]

    # Viewer sees shared inbox in /users/me/inboxes & cannot delete it (RBAC viewer < member)
    v_inboxes = await client.get("/api/v1/users/me/inboxes", headers=viewer_h)
    assert any(x["id"] == inbox_id for x in v_inboxes.json())
    v_del = await client.delete(f"/api/v1/inboxes/{inbox_id}", headers=viewer_h)
    assert v_del.status_code == 403

    # PIN-locked share link
    sh = await client.post(f"/api/v1/inboxes/{inbox_id}/share-link", headers=owner_h, json={"expires_in_days": 7, "password": "4321"})
    assert sh.status_code == 200
    share_token = sh.json()["share_token"]
    assert (await client.get(f"/api/v1/shared-inboxes/{share_token}")).status_code == 401
    assert (await client.get(f"/api/v1/shared-inboxes/{share_token}", headers={"X-Share-Password": "0000"})).status_code == 403
    ok_sh = await client.get(f"/api/v1/shared-inboxes/{share_token}", headers={"X-Share-Password": "4321"})
    assert ok_sh.status_code == 200

    # Chat bridge redacted payload check
    dummy_msg = Message(
        id=uuid.uuid4(),
        inbox_id=uuid.uuid4(),
        from_address="alerts@bank.com",
        subject="Your OTP 991122",
        otp_detected=True,
        otp_code="991122",
        received_at=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )
    redacted_payload = build_chat_payload(
        provider="discord",
        inbox_address="homebills@tmpbox.live",
        message=dummy_msg,
        redact_sensitive=True,
    )
    assert "991122" not in redacted_payload["content"]
    assert "alerts@bank.com" not in redacted_payload["content"]

    # BYO SMS-Webhook Bridge feeds into Shared OTP Vault
    sms_b = await client.post("/api/v1/users/me/sms-bridges", headers=owner_h, json={"name": "Mom Android"})
    assert sms_b.status_code == 201
    ingest_token = sms_b.json()["ingest_token"]
    ing = await client.post(
        f"/api/v1/inbound/sms/{ingest_token}",
        json={"sender": "HDFC-Bank", "body": "OTP is 558811 for UPI login"},
    )
    assert ing.status_code == 201 and ing.json()["otp_code"] == "558811"
    otp_feed = await client.get("/api/v1/users/otp-feed", headers=owner_h)
    assert any(o["otp_code"] == "558811" for o in otp_feed.json()["otps"])

    # Searchable attachment text index + calm newsletter digest
    async with session_factory() as db:
        m = Message(
            id=uuid.uuid4(),
            inbox_id=uuid.UUID(inbox_id),
            from_address="weekly@substack.com",
            subject="Tech Weekly Digest",
            category="promotional",
            tracking_pixels_stripped=4,
            received_at=datetime.now(UTC),
            expires_at=datetime.now(UTC) + timedelta(days=30),
        )
        db.add(m)
        await db.flush()
        db.add(
            Attachment(
                id=uuid.uuid4(),
                message_id=m.id,
                original_filename="electric-bill.txt",
                content_type="text/plain",
                size_bytes=40,
                object_key="attachments/fake/bill.txt",
                extracted_text="Total Electricity Invoice Amount $84.50",
                is_quarantined=False,
            )
        )
        await db.commit()

    srch = await client.get("/api/v1/users/me/search-attachments?q=Electricity", headers=owner_h)
    assert srch.status_code == 200 and len(srch.json()) == 1
    dig = await client.get("/api/v1/users/me/newsletter-digest", headers=owner_h)
    assert dig.status_code == 200 and dig.json()["total_trackers_blocked"] >= 4


# ---------------------------------------------------------------------------
# 4. PRO DEVELOPER: Surge Grace, CI Wait, Inject, Match, Extract, QA Audit, Portal, Support, Staging Sink
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_pro_developer_suite_ci_qa_staging_sink_and_surge_grace(roadmap_env):
    client, session_factory, _ = roadmap_env
    pro_user, pro_token = await _create_user_with_plan(session_factory, "pro", "prodev@example.com")
    headers = {"Authorization": f"Bearer {pro_token}"}

    # Rate limit soft 15% surge grace helper check (synchronous)
    key = f"test-surge-{uuid.uuid4()}"
    for _ in range(10):
        allowed, rl_headers = check_api_rate_limit(key, limit_per_min=10)
        assert allowed is True and "X-RateLimit-Surge-Grace" not in rl_headers
    # 11th request hits 15% soft surge grace (ceil 10*1.15 -> 11) before hard 429 on 12th
    allowed_grace, grace_headers = check_api_rate_limit(key, limit_per_min=10)
    assert allowed_grace is True and "X-RateLimit-Surge-Grace" in grace_headers
    allowed_over, _ = check_api_rate_limit(key, limit_per_min=10)
    assert allowed_over is False

    # Create inbox + synthetic CI inject
    ib = await client.post("/api/v1/users/me/inboxes", headers=headers, json={"custom_alias": "ciworker"})
    assert ib.status_code == 201
    inbox_id = ib.json()["id"]

    s3_mem = _mock_s3()
    with (
        patch("workers.email_processor.AsyncSessionLocal", session_factory),
        patch("workers.email_processor.get_s3_client", return_value=s3_mem),
    ):
        inj = await client.post(
            f"/api/v1/inboxes/{inbox_id}/inject",
            headers=headers,
            json={
                "sender": "ci@github.com",
                "subject": "Reset link #420",
                "body_text": "Verify code 882211 at https://app.example.com/reset?t=abc",
                "body_html": '<p>Reset <a href="https://app.example.com/reset?t&#x3D;abc">here</a></p>',
            },
        )
        assert inj.status_code == 201
        msg_id = inj.json()["processing_result"]["message_id"]

    # Regex match decoding &#x3D; + schema extraction + QA audit
    with patch("routers.messages.get_s3_client", return_value=s3_mem):
        m_res = await client.post(
            f"/api/v1/messages/{msg_id}/match",
            headers=headers,
            json={"pattern": r"reset\?t=([a-z]+)", "target": "html"},
        )
        assert m_res.status_code == 200 and m_res.json()["matched"] is True
        assert "abc" in m_res.json()["matches"][0]["groups"]

        sch = await client.post(
            "/api/v1/users/me/extractors",
            headers=headers,
            json={"name": "ResetSchema", "fields_spec": {"code": r"code\s+(\d{6})"}},
        )
        assert sch.status_code == 201
        ext = await client.post(
            f"/api/v1/messages/{msg_id}/extract",
            headers=headers,
            json={"schema_id": sch.json()["id"]},
        )
        assert ext.status_code == 200 and ext.json()["extracted"]["code"] == "882211"

        qa = await client.get(f"/api/v1/messages/{msg_id}/qa-audit", headers=headers)
        assert qa.status_code == 200 and "accessibility_issues" in qa.json() and "qa_score" in qa.json()

    # waitForEmail with fields projection
    w = await client.get(
        f"/api/v1/inboxes/{inbox_id}/messages/wait?timeout_seconds=1&fields=id,subject,otp_code",
        headers=headers,
    )
    assert w.status_code == 200 and w.json()["otp_code"] == "882211"

    # QA Portal, VIP Support Ticket (1h SLA), Staging Sink info
    portal = await client.post("/api/v1/users/me/qa-portals", headers=headers, json={"title": "PR #420", "inbox_ids": [inbox_id]})
    assert portal.status_code == 201
    sup = await client.post("/api/v1/users/me/support-tickets", headers=headers, json={"topic": "CI Throughput", "message": "Need help"})
    assert sup.status_code == 201 and sup.json()["sla_target_hours"] == 1
    sink = await client.get("/api/v1/users/me/staging-sink", headers=headers)
    assert sink.status_code == 200 and sink.json()["smtp_port"] > 0

    # Isolated asyncio Staging SMTP Sink session protocol test
    written: list[bytes] = []
    reader = asyncio.StreamReader()
    for line in [
        b"EHLO localhost\r\n",
        b"MAIL FROM:<ci@staging.local>\r\n",
        b"RCPT TO:<ciworker@mail.example.com>\r\n",
        b"DATA\r\n",
        b"Subject: Sink Test\r\n\r\nHello\r\n.\r\n",
        b"QUIT\r\n",
    ]:
        reader.feed_data(line)
    reader.feed_eof()
    writer = MagicMock()
    writer.write = lambda b: written.append(b)
    writer.drain = AsyncMock()
    writer.close = MagicMock()
    writer.wait_closed = AsyncMock()
    writer.get_extra_info = MagicMock(return_value=("127.0.0.1", 55555))

    captured_cb = AsyncMock()
    await handle_staging_smtp_session(reader, writer, on_deliver=captured_cb)
    assert captured_cb.await_count == 1
    assert any(b"250 2.0.0 OK" in chunk for chunk in written)
    assert match_body_regex(
        pattern=r"t=([a-z]+)",
        subject="s",
        body_text="t",
        body_html="t&#x3D;xyz",
        target="html",
    )["matched"] is True
    assert run_qa_audit(
        subject="Sub",
        body_text="Body",
        body_html="<p>Hi</p>",
        raw_headers={},
        spam_score=0.5,
        spf_status="pass",
        dkim_status="pass",
        dmarc_status="pass",
    )["spam_score"] == 0.5

    # Global webhook event inspector + redeliver
    ep_res = await client.post(
        "/api/v1/webhooks",
        headers=headers,
        json={"url": "https://hooks.example.com/ci", "events": ["message.received"]},
    )
    assert ep_res.status_code == 201
    ep_id = uuid.UUID(ep_res.json()["id"])

    async with session_factory() as db:
        ev = WebhookEvent(
            id=uuid.uuid4(),
            endpoint_id=ep_id,
            event_type="message.received",
            payload={"event": "message.received"},
            delivered=False,
            attempts=1,
        )
        db.add(ev)
        await db.commit()
        ev_id = str(ev.id)

    all_ev = await client.get("/api/v1/webhooks/events", headers=headers)
    assert all_ev.status_code == 200 and any(e["id"] == ev_id for e in all_ev.json())

    mock_http_resp = MagicMock(status_code=200, is_success=True)
    mock_http_client = MagicMock()
    mock_http_client.__aenter__ = AsyncMock(return_value=mock_http_client)
    mock_http_client.__aexit__ = AsyncMock(return_value=False)
    mock_http_client.post = AsyncMock(return_value=mock_http_resp)

    with patch("routers.webhooks.httpx.AsyncClient", return_value=mock_http_client):
        red = await client.post(f"/api/v1/webhooks/events/{ev_id}/redeliver", headers=headers)
        assert red.status_code == 200 and red.json()["delivered"] is True
