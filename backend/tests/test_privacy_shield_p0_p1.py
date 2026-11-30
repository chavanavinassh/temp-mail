"""
Tests for P0/P1 Consumer & Privacy Shield features:
1. Curated clean consumer domain pool (`Personal`+ unlocked, `Free` denied).
2. Private wildcard subdomain claiming (`* @handle.<domain>`), Postfix validation,
   and automatic on-the-fly alias inbox creation on inbound delivery.
3. Per-inbox pause kill-switch blocking SMTP validation, async worker, and simulation.
4. Owner-only passive clean forwarding (enforcing zero third-party targets & tracking removal).
5. Claiming/saving an active anonymous guest inbox into an authenticated account before expiry.
"""
from __future__ import annotations

import email.message
import uuid
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from auth.security import create_access_token, hash_password
from billing.stripe_client import PLAN_PRICING
from config import get_settings
from database import Base, get_db
from main import app
from models import Inbox, Plan, UsageRecord, User
from workers.email_processor import _async_process

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def privacy_env():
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


async def _create_user(session_factory, plan_name: str, email_prefix: str) -> tuple[uuid.UUID, str, str]:
    async with session_factory() as db:
        plan = (await db.execute(select(Plan).where(Plan.name == plan_name))).scalar_one()
        email = f"{email_prefix}_{uuid.uuid4().hex[:6]}@example.com"
        user = User(
            id=uuid.uuid4(),
            email=email,
            password_hash=hash_password("StrongPassword123!"),
            is_active=True,
            is_verified=True,
            plan_id=plan.id,
        )
        db.add(user)
        await db.commit()
        return user.id, email, create_access_token(user.id, email)


@pytest.mark.asyncio
async def test_clean_pool_domains_and_personal_access(privacy_env):
    """Curated clean pool domains are listed publicly and usable by Personal+ accounts only."""
    client, session_factory = privacy_env
    _, _, free_tok = await _create_user(session_factory, "free", "free_pool")
    _, _, personal_tok = await _create_user(session_factory, "personal", "pers_pool")

    pool_res = await client.get("/api/v1/domains/clean-pool")
    assert pool_res.status_code == 200
    domains = [d["domain"] for d in pool_res.json()]
    assert "shieldinbox.io" in domains

    # Free denied on clean pool domain
    free_resp = await client.post(
        "/api/v1/users/me/inboxes",
        json={"domain": "shieldinbox.io"},
        headers={"Authorization": f"Bearer {free_tok}"},
    )
    assert free_resp.status_code == 403

    # Personal allowed on clean pool domain + custom handle
    pers_resp = await client.post(
        "/api/v1/users/me/inboxes",
        json={"domain": "shieldinbox.io", "custom_alias": "checkout-vip"},
        headers={"Authorization": f"Bearer {personal_tok}"},
    )
    assert pers_resp.status_code == 201
    assert pers_resp.json()["address"] == "checkout-vip@shieldinbox.io"


@pytest.mark.asyncio
async def test_private_subdomain_claim_validation_and_autospawn(privacy_env):
    """Personal user can claim @handle.<domain>, pass validate-recipient, and auto-create on inbound email."""
    client, session_factory = privacy_env
    user_id, _, tok = await _create_user(session_factory, "personal", "sub_owner")
    headers = {"Authorization": f"Bearer {tok}"}
    settings = get_settings()

    # Claim subdomain handle
    patch_res = await client.patch(
        "/api/v1/users/me/privacy-shield",
        json={"alias_subdomain": "alexpriv"},
        headers=headers,
    )
    assert patch_res.status_code == 200
    shield = patch_res.json()
    assert shield["alias_subdomain"] == "alexpriv"
    assert shield["subdomain_host"] == f"alexpriv.{settings.inbox_domain}"

    # Create explicit inbox on subdomain
    explicit_res = await client.post(
        "/api/v1/users/me/inboxes",
        json={"use_subdomain": True, "custom_alias": "billing"},
        headers=headers,
    )
    assert explicit_res.status_code == 201
    assert explicit_res.json()["address"] == f"billing@alexpriv.{settings.inbox_domain}"

    # Postfix internal validate-recipient accepts wildcard unknown local-part on alexpriv subdomain
    wildcard_addr = f"netflix@alexpriv.{settings.inbox_domain}"
    val_res = await client.post("/internal/validate-recipient", json={"address": wildcard_addr})
    assert val_res.status_code == 200
    assert val_res.json()["valid"] is True
    assert val_res.json()["subdomain_owner"] == str(user_id)

    # Inbound email processor auto-provisions the inbox and stores the message
    msg = email.message.EmailMessage()
    msg["From"] = "security@netflix.example"
    msg["To"] = wildcard_addr
    msg["Subject"] = "Your Netflix login code 482910"
    msg["Message-ID"] = f"<{uuid.uuid4()}@netflix.example>"
    msg.set_content("Your code is 482910.")
    result = await _async_process(msg.as_bytes(), wildcard_addr)
    assert result is not None and result["status"] == "processed"

    # Verify auto-spawned inbox appears in user's private inboxes list and has delivered OTP message
    list_res = await client.get("/api/v1/users/me/inboxes", headers=headers)
    assert list_res.status_code == 200
    spawned = next((ib for ib in list_res.json() if ib["address"] == wildcard_addr), None)
    assert spawned is not None
    msgs_res = await client.get(f"/api/v1/inboxes/{spawned['id']}/messages", headers=headers)
    assert msgs_res.status_code == 200
    assert any(m["otp_code"] == "482910" for m in msgs_res.json())


@pytest.mark.asyncio
async def test_inbox_pause_kill_switch_and_clean_owner_forwarding(privacy_env):
    """Pause kill-switch blocks delivery across SMTP/worker/sim; forwarding obeys owner-only guard."""
    client, session_factory = privacy_env
    user_id, user_email, tok = await _create_user(session_factory, "personal", "fwd_owner")
    headers = {"Authorization": f"Bearer {tok}"}

    # Forwarding to third-party email MUST be rejected (403 receive-only guard)
    bad_fwd = await client.patch(
        "/api/v1/users/me/privacy-shield",
        json={"forwarding_target_email": "stranger@otherdomain.com"},
        headers=headers,
    )
    assert bad_fwd.status_code == 403

    # Enable passive self-forwarding to verified owner email
    ok_fwd = await client.patch(
        "/api/v1/users/me/privacy-shield",
        json={"forwarding_enabled": True, "forwarding_target_email": user_email},
        headers=headers,
    )
    assert ok_fwd.status_code == 200
    assert ok_fwd.json()["forwarding_enabled"] is True

    # Create private inbox
    ib_res = await client.post("/api/v1/users/me/inboxes", json={"custom_alias": "shopping"}, headers=headers)
    assert ib_res.status_code == 201
    inbox_id = ib_res.json()["id"]
    inbox_addr = ib_res.json()["address"]

    # Turn ON per-inbox forwarding and pause kill-switch
    ctrl_res = await client.patch(
        f"/api/v1/users/me/inboxes/{inbox_id}/controls",
        json={"is_paused": True, "forwarding_enabled": True, "custom_label": "Shopping Shield"},
        headers=headers,
    )
    assert ctrl_res.status_code == 200
    assert ctrl_res.json()["is_paused"] is True
    assert ctrl_res.json()["forwarding_enabled"] is True
    assert ctrl_res.json()["custom_label"] == "Shopping Shield"

    # Paused inbox rejects SMTP validation and simulate-email with 423
    val_paused = await client.post("/internal/validate-recipient", json={"address": inbox_addr})
    assert val_paused.status_code == 200
    assert val_paused.json()["valid"] is False
    assert val_paused.json()["reason"] == "inbox_paused"

    sim_paused = await client.post(f"/api/v1/inboxes/{inbox_id}/simulate-email", json={})
    assert sim_paused.status_code == 423

    # Unpause inbox -> simulation succeeds AND clean forward audit record is logged
    res_unpause = await client.patch(
        f"/api/v1/users/me/inboxes/{inbox_id}/controls",
        json={"is_paused": False},
        headers=headers,
    )
    assert res_unpause.status_code == 200

    sim_ok = await client.post(f"/api/v1/inboxes/{inbox_id}/simulate-email", json={})
    assert sim_ok.status_code == 200
    assert sim_ok.json()["status"] == "delivered"

    async with session_factory() as db:
        rec = (
            await db.execute(
                select(UsageRecord).where(
                    UsageRecord.user_id == user_id,
                    UsageRecord.event_type == "clean_forward",
                )
            )
        ).scalar_one_or_none()
        assert rec is not None
        assert rec.event_metadata["inbox_id"] == inbox_id
        assert rec.event_metadata["pixels_stripped"] >= 1


@pytest.mark.asyncio
async def test_claim_guest_inbox_before_expiry(privacy_env):
    """Authenticated user can claim an ephemeral guest inbox and extend its lifetime."""
    client, session_factory = privacy_env
    _, _, personal_tok = await _create_user(session_factory, "personal", "claimer")

    # 1. Guest creates temporary inbox & receives an OTP
    guest_res = await client.post("/api/v1/inboxes", json={})
    assert guest_res.status_code == 201
    guest_inbox = guest_res.json()
    guest_id = guest_inbox["id"]
    guest_token = guest_inbox["access_token"]

    sim_res = await client.post(f"/api/v1/inboxes/{guest_id}/simulate-email", json={})
    assert sim_res.status_code == 200

    # 2. Wrong token rejected
    bad_claim = await client.post(
        "/api/v1/users/me/inboxes/claim",
        json={"inbox_id": guest_id, "inbox_access_token": "wrong_token_value"},
        headers={"Authorization": f"Bearer {personal_tok}"},
    )
    assert bad_claim.status_code == 403

    # 3. Valid claim transfers ownership & extends retention to ~30 days
    claim_res = await client.post(
        "/api/v1/users/me/inboxes/claim",
        json={"inbox_id": guest_id, "inbox_access_token": guest_token},
        headers={"Authorization": f"Bearer {personal_tok}"},
    )
    assert claim_res.status_code == 200
    claimed = claim_res.json()
    assert claimed["id"] == guest_id
    assert claimed["plan_type"] == "personal"

    exp_dt = datetime.fromisoformat(claimed["expires_at"].replace("Z", "+00:00"))
    if exp_dt.tzinfo is None:
        exp_dt = exp_dt.replace(tzinfo=UTC)
    assert (exp_dt - datetime.now(UTC)).days >= 28

    # 4. Old anonymous token can no longer access claimed inbox, but owner JWT can
    old_anon = await client.get(
        f"/api/v1/inboxes/{guest_id}/messages",
        headers={"Authorization": f"Bearer {guest_token}"},
    )
    assert old_anon.status_code in (401, 403)

    owner_msgs = await client.get(
        f"/api/v1/inboxes/{guest_id}/messages",
        headers={"Authorization": f"Bearer {personal_tok}"},
    )
    assert owner_msgs.status_code == 200
    assert len(owner_msgs.json()) == 1
