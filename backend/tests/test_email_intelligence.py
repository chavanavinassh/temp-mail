"""
Comprehensive tests for advanced email intelligence and subscription plan levels:
1. QR pairing and mobile session exchange
2. Read-only guest inbox sharing
3. OTP extraction, brand identification (Google, Amazon, GitHub, etc.), and expiry hint
4. Star, read/unread, and custom message tags
5. Dedicated Smart OTP Center feed
6. Email intelligence analytics dashboard
7. AI Email Summarizer
8. Phishing heuristics and authentication signals (SPF, DKIM)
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
from database import Base, get_db
from main import app
from models import Inbox, Message, Plan, User
from security.email_intelligence import (
    classify_email_category,
    detect_phishing_links,
    extract_otp_details,
    generate_email_summary,
)

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def features_fixture():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    # Seed plans
    async with session_factory() as db:
        free_plan = Plan(id=uuid.uuid4(), name="free", display_name="Free Plan", max_inboxes=1, retention_seconds=600)
        personal_plan = Plan(id=uuid.uuid4(), name="personal", display_name="Personal Plan", max_inboxes=5, retention_seconds=7*86400, api_access=True)
        plus_plan = Plan(id=uuid.uuid4(), name="plus", display_name="Plus Plan", max_inboxes=25, retention_seconds=30*86400, api_access=True, custom_domain_access=True, webhook_access=True)
        pro_plan = Plan(id=uuid.uuid4(), name="pro", display_name="Pro Plan", max_inboxes=100, retention_seconds=90*86400, api_access=True, custom_domain_access=True, webhook_access=True)
        db.add_all([free_plan, personal_plan, plus_plan, pro_plan])

        user_free = User(id=uuid.uuid4(), email="free@example.com", password_hash=hash_password("Password123!"), plan=free_plan)
        user_personal = User(id=uuid.uuid4(), email="personal@example.com", password_hash=hash_password("Password123!"), plan=personal_plan)
        user_plus = User(id=uuid.uuid4(), email="plus@example.com", password_hash=hash_password("Password123!"), plan=plus_plan)
        user_pro = User(id=uuid.uuid4(), email="pro@example.com", password_hash=hash_password("Password123!"), plan=pro_plan)
        db.add_all([user_free, user_personal, user_plus, user_pro])
        await db.commit()

        u_free_id, u_free_email = user_free.id, user_free.email
        u_personal_id, u_personal_email = user_personal.id, user_personal.email
        u_plus_id, u_plus_email = user_plus.id, user_plus.email
        u_pro_id, u_pro_email = user_pro.id, user_pro.email

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    token_free = create_access_token(u_free_id, u_free_email)
    token_personal = create_access_token(u_personal_id, u_personal_email)
    token_plus = create_access_token(u_plus_id, u_plus_email)
    token_pro = create_access_token(u_pro_id, u_pro_email)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, {
            "free": token_free,
            "personal": token_personal,
            "plus": token_plus,
            "pro": token_pro,
        }, session_factory

    app.dependency_overrides.clear()
    await engine.dispose()


# ---------------------------------------------------------------------------
# Unit tests for email_intelligence pure functions
# ---------------------------------------------------------------------------


def test_extract_otp_details_google():
    text = "G-849201 is your Google verification code. Do not share it. Valid for 10 minutes."
    detected, code, service, expiry = extract_otp_details(text, from_str="Google Accounts <no-reply@google.com>", subject="Security Code")
    assert detected is True
    assert code == "G-849201"
    assert service == "Google"
    assert expiry == "10 minutes"


def test_extract_otp_details_amazon():
    text = "Your Amazon verification OTP is 495951. Expires in 5 mins."
    detected, code, service, expiry = extract_otp_details(text, from_str="account-update@amazon.in", subject="Amazon OTP")
    assert detected is True
    assert code == "495951"
    assert service == "Amazon"
    assert expiry == "5 mins"


def test_extract_otp_details_github():
    text = "Your verification code is 827717. Use this to verify your GitHub session."
    detected, code, service, _ = extract_otp_details(text, from_str="GitHub Support <support@github.com>", subject="Verification code")
    assert detected is True
    assert code == "827717"
    assert service == "GitHub"


def test_classify_email_category():
    assert classify_email_category("Your OTP", "auth@test.com", "code 123456", is_otp=True) == "otp"
    assert classify_email_category("Summer Sale! 50% off", "store@nike.com", "Unsubscribe here for promo discounts", is_otp=False) == "promotional"
    assert classify_email_category("New connection request", "notifications@linkedin.com", "View profile on LinkedIn", is_otp=False) == "social"
    assert classify_email_category("Receipt for Order #1234", "billing@acme.com", "Thank you for your purchase.", is_otp=False) == "transactional"


def test_detect_phishing_links():
    # Misleading display text vs href domain
    phishing_html = '<a href="http://evil-attacker.com/login">https://paypal.com/signin</a>'
    assert detect_phishing_links(phishing_html) is True

    # IP address link
    ip_html = '<a href="http://192.168.1.50/verify">Click here to verify</a>'
    assert detect_phishing_links(ip_html) is True

    # Legitimate link
    safe_html = '<a href="https://paypal.com/signin">https://paypal.com/signin</a>'
    assert detect_phishing_links(safe_html) is False


def test_generate_email_summary():
    long_email = (
        "Welcome to our premium cloud service. "
        "Your account verification code is 492019 and action required within 24 hours. "
        "Your invoice payment of $49 is scheduled for November 30. "
        "Thank you for being a valued customer and choosing our platform."
    )
    summary = generate_email_summary(long_email, subject="Welcome & Account Activation")
    assert "•" in summary
    assert "Action:" in summary or "Key Detail:" in summary


# ---------------------------------------------------------------------------
# API Integration Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_qr_pair_and_mobile_session_exchange(features_fixture):
    """Test generating a short-lived QR pairing token and resolving it on another device."""
    client, _, _ = features_fixture

    # 1. Create a public inbox
    res = await client.post("/api/v1/inboxes")
    assert res.status_code == 201
    inbox_data = res.json()
    inbox_id = inbox_data["id"]
    access_token = inbox_data["access_token"]

    # 2. Generate QR pairing token
    pair_req = await client.post(
        f"/api/v1/inboxes/{inbox_id}/pair-token",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert pair_req.status_code == 200
    pair_data = pair_req.json()
    pair_token = pair_data["share_token"]
    assert pair_token.startswith("pt_")

    # 3. Mobile device resolves QR pair token
    res_pair = await client.get(f"/api/v1/inboxes/pair/{pair_token}")
    assert res_pair.status_code == 200
    mobile_session = res_pair.json()
    assert mobile_session["inbox_id"] == inbox_id
    assert mobile_session["access_token"] == pair_token

    # 4. Mobile device accesses inbox messages using the pairing token
    msg_res = await client.get(
        f"/api/v1/inboxes/{inbox_id}/messages",
        headers={"Authorization": f"Bearer {pair_token}"},
    )
    assert msg_res.status_code == 200


@pytest.mark.asyncio
async def test_read_only_inbox_sharing(features_fixture):
    """Test generating and accessing read-only guest share links."""
    client, tokens, _ = features_fixture

    # Create private inbox on Plus account
    res = await client.post(
        "/api/v1/users/me/inboxes",
        json={"custom_alias": "teamshare"},
        headers={"Authorization": f"Bearer {tokens['plus']}"},
    )
    assert res.status_code == 201
    inbox_id = res.json()["id"]

    # Generate share link
    share_res = await client.post(
        f"/api/v1/inboxes/{inbox_id}/share-link",
        headers={"Authorization": f"Bearer {tokens['plus']}"},
    )
    assert share_res.status_code == 200
    share_token = share_res.json()["share_token"]
    assert share_token.startswith("sh_")

    # Public guest views shared inbox
    guest_res = await client.get(f"/api/v1/shared-inboxes/{share_token}")
    assert guest_res.status_code == 200
    assert guest_res.json()["inbox"]["is_read_only"] is True

    # Revoke share link
    del_res = await client.delete(
        f"/api/v1/inboxes/{inbox_id}/share-link",
        headers={"Authorization": f"Bearer {tokens['plus']}"},
    )
    assert del_res.status_code == 204

    # Subsequent guest view fails with 404
    guest_fail = await client.get(f"/api/v1/shared-inboxes/{share_token}")
    assert guest_fail.status_code == 404


@pytest.mark.asyncio
async def test_message_organization_star_and_read_status(features_fixture):
    """Test star toggle and manual read/unread status."""
    client, _, session_factory = features_fixture

    # Create inbox and message directly
    inbox_id = uuid.uuid4()
    msg_id = uuid.uuid4()
    now = datetime.now(UTC)

    async with session_factory() as db:
        inbox = Inbox(
            id=inbox_id,
            address="testorg@tempmail.local",
            access_token_hash="testhash123",
            expires_at=now + timedelta(days=1),
        )
        msg = Message(
            id=msg_id,
            inbox_id=inbox_id,
            from_address="sender@example.com",
            subject="Important Test Email",
            received_at=now,
            is_read=False,
            is_starred=False,
            expires_at=now + timedelta(days=1),
        )
        db.add_all([inbox, msg])
        await db.commit()

    # Patch star status
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("routers.inboxes._get_client_token", lambda req: "rawtoken")
        mp.setattr("routers.inboxes._hash_token", lambda tok: "testhash123")

        # Star the message
        star_res = await client.patch(
            f"/api/v1/messages/{msg_id}/star",
            headers={"Authorization": "Bearer rawtoken"},
        )
        assert star_res.status_code == 200
        assert star_res.json()["is_starred"] is True

        # Toggle star off
        unstar_res = await client.patch(
            f"/api/v1/messages/{msg_id}/star",
            headers={"Authorization": "Bearer rawtoken"},
        )
        assert unstar_res.status_code == 200
        assert unstar_res.json()["is_starred"] is False

        # Mark as read
        read_res = await client.patch(
            f"/api/v1/messages/{msg_id}/read-status",
            json={"is_read": True},
            headers={"Authorization": "Bearer rawtoken"},
        )
        assert read_res.status_code == 200
        assert read_res.json()["is_read"] is True


@pytest.mark.asyncio
async def test_custom_message_tags_plan_gating(features_fixture):
    """Custom tags require Plus or Pro."""
    client, tokens, session_factory = features_fixture

    # Create private inboxes for Free and Plus
    now = datetime.now(UTC)
    free_inbox_id = uuid.uuid4()
    prem_inbox_id = uuid.uuid4()
    free_msg_id = uuid.uuid4()
    prem_msg_id = uuid.uuid4()

    async with session_factory() as db:
        res_free = await db.execute(select(User).where(User.email == "free@example.com"))
        u_free = res_free.scalar_one()
        res_prem = await db.execute(select(User).where(User.email == "plus@example.com"))
        u_prem = res_prem.scalar_one()

        inbox_free = Inbox(id=free_inbox_id, user_id=u_free.id, address="freeinbox@tempmail.local", access_token_hash="hash", expires_at=now + timedelta(days=1))
        inbox_prem = Inbox(id=prem_inbox_id, user_id=u_prem.id, address="plusinbox@tempmail.local", access_token_hash="hash", expires_at=now + timedelta(days=1))
        msg_free = Message(id=free_msg_id, inbox_id=free_inbox_id, from_address="a@b.com", received_at=now, expires_at=now + timedelta(days=1))
        msg_prem = Message(id=prem_msg_id, inbox_id=prem_inbox_id, from_address="a@b.com", received_at=now, expires_at=now + timedelta(days=1))

        db.add_all([inbox_free, inbox_prem, msg_free, msg_prem])
        await db.commit()

    # Free user attempting to set tags -> 403 Forbidden
    res_f = await client.patch(
        f"/api/v1/messages/{free_msg_id}/tags",
        json={"tags": ["Testing", "Urgent"]},
        headers={"Authorization": f"Bearer {tokens['free']}"},
    )
    assert res_f.status_code == 403

    # Plus user setting tags -> 200 OK
    res_p = await client.patch(
        f"/api/v1/messages/{prem_msg_id}/tags",
        json={"tags": ["Testing", "Urgent"]},
        headers={"Authorization": f"Bearer {tokens['plus']}"},
    )
    assert res_p.status_code == 200
    assert res_p.json()["tags"] == ["Testing", "Urgent"]


@pytest.mark.asyncio
async def test_smart_otp_center_feed(features_fixture):
    """Test dedicated Smart OTP Center returns OTP items across active inboxes."""
    client, tokens, session_factory = features_fixture

    # Free user denied access to OTP Center -> 403
    res_denied = await client.get(
        "/api/v1/users/otp-feed",
        headers={"Authorization": f"Bearer {tokens['free']}"},
    )
    assert res_denied.status_code == 403

    # Seed an inbox with an OTP message for Personal user
    now = datetime.now(UTC)
    async with session_factory() as db:
        res = await db.execute(select(User).where(User.email == "personal@example.com"))
        u_personal = res.scalar_one()

        inbox = Inbox(id=uuid.uuid4(), user_id=u_personal.id, address="personalotp@tempmail.local", access_token_hash="hash", expires_at=now + timedelta(days=1))
        db.add(inbox)
        await db.flush()

        msg = Message(
            id=uuid.uuid4(),
            inbox_id=inbox.id,
            from_address="no-reply@google.com",
            subject="Google Security Code",
            otp_detected=True,
            otp_code="G-194820",
            otp_service="Google",
            otp_expiry_hint="10 minutes",
            received_at=now,
            expires_at=now + timedelta(days=1),
        )
        db.add(msg)
        await db.commit()

    # Personal user retrieves OTP feed -> 200
    feed_res = await client.get(
        "/api/v1/users/otp-feed",
        headers={"Authorization": f"Bearer {tokens['personal']}"},
    )
    assert feed_res.status_code == 200
    data = feed_res.json()
    assert len(data["otps"]) >= 1
    assert data["otps"][0]["otp_code"] == "G-194820"
    assert data["otps"][0]["otp_service"] == "Google"
    assert data["otps"][0]["otp_expiry_hint"] == "10 minutes"


@pytest.mark.asyncio
async def test_email_intelligence_analytics(features_fixture):
    """Test Email Intelligence dashboard returns category and tracker statistics."""
    client, tokens, session_factory = features_fixture

    # Personal user denied access to Email Intelligence -> 403
    res_denied = await client.get(
        "/api/v1/users/email-intelligence",
        headers={"Authorization": f"Bearer {tokens['personal']}"},
    )
    assert res_denied.status_code == 403

    # Seed messages for Pro user
    now = datetime.now(UTC)
    async with session_factory() as db:
        res = await db.execute(select(User).where(User.email == "pro@example.com"))
        u_pro = res.scalar_one()

        inbox = Inbox(id=uuid.uuid4(), user_id=u_pro.id, address="prointel@tempmail.local", access_token_hash="hash", expires_at=now + timedelta(days=1))
        db.add(inbox)
        await db.flush()

        m1 = Message(id=uuid.uuid4(), inbox_id=inbox.id, from_address="auth@google.com", subject="OTP", category="otp", otp_detected=True, tracking_pixels_stripped=2, received_at=now, expires_at=now+timedelta(days=1))
        m2 = Message(id=uuid.uuid4(), inbox_id=inbox.id, from_address="sales@newsletter.com", subject="Promo", category="promotional", tracking_pixels_stripped=1, received_at=now, expires_at=now+timedelta(days=1))
        db.add_all([m1, m2])
        await db.commit()

    # Pro user retrieves analytics -> 200
    intel_res = await client.get(
        "/api/v1/users/email-intelligence",
        headers={"Authorization": f"Bearer {tokens['pro']}"},
    )
    assert intel_res.status_code == 200
    intel = intel_res.json()
    assert intel["total_received"] == 2
    assert intel["tracking_pixels_blocked"] == 3
    assert intel["categories"]["otp"] == 1
    assert intel["categories"]["promotional"] == 1
    assert len(intel["top_senders"]) >= 1
