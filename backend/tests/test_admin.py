"""
Tests for Module F — Admin and Operations Control Center:
- Authentication & RBAC (401 for unauthenticated, 403 for non-admin users)
- 1. Global Dashboard KPI metrics
- 2. Domain Management (list, create, update, delete)
- 3. Mail Server Monitoring & queue health
- 4. Inbox Management & purge
- 5. User Management (status suspend/activate, plan reassign)
- 6. Plan & Subscription Management (live quotas, retention limits)
- 7. API Key Administration (list, revoke)
- 8. Abuse Prevention & Security (triage, freeze inbox, security events)
- 9. Email Monitoring & Failures
- 10. Storage Management (metrics, garbage collection)
- 11. System Settings & Feature Flags (dynamic retention, feature toggles)
- 12. Audit Trail logging
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from auth.security import create_access_token, hash_password
from database import Base, get_db
from main import app
from models import (
    AbuseReport,
    ApiKey,
    Attachment,
    AuditLog,
    Domain,
    EmailFailureLog,
    Inbox,
    Message,
    Plan,
    SecurityEvent,
    SystemSetting,
    User,
)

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
    yield session_factory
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


@pytest_asyncio.fixture
async def seed_data(test_db):
    """Seed test plans, users (admin & regular), and demo data."""
    async with test_db() as session:
        # Seed Plans
        free_plan = Plan(
            id=uuid.uuid4(),
            name="free",
            display_name="Free Tier",
            max_inboxes=1,
            retention_seconds=600,
            max_message_size_bytes=10485760,
            api_access=False,
            webhook_access=False,
            custom_domain_access=False,
            price_inr_monthly=0,
            is_active=True,
        )
        biz_plan = Plan(
            id=uuid.uuid4(),
            name="pro",
            display_name="Pro Plan",
            max_inboxes=100,
            retention_seconds=7776000,
            max_message_size_bytes=26214400,
            api_access=True,
            webhook_access=True,
            custom_domain_access=True,
            price_inr_monthly=1999,
            is_active=True,
        )
        session.add_all([free_plan, biz_plan])
        await session.flush()

        # Regular user
        reg_user = User(
            id=uuid.uuid4(),
            email="regular@example.com",
            password_hash=hash_password("Password12345!"),
            is_active=True,
            is_verified=True,
            is_admin=False,
            plan_id=free_plan.id,
            region="in-1",
        )
        # Admin user
        admin_user = User(
            id=uuid.uuid4(),
            email="admin@tempmail.dev",
            password_hash=hash_password("Password12345!"),
            is_active=True,
            is_verified=True,
            is_admin=True,
            plan_id=biz_plan.id,
            region="in-1",
        )
        session.add_all([reg_user, admin_user])
        await session.flush()

        # Seed an inbox
        inbox = Inbox(
            id=uuid.uuid4(),
            address="testinbox@tempmail.dev",
            access_token_hash="fakehash123",
            user_id=reg_user.id,
            status="active",
            expires_at=datetime.now(UTC),
        )
        session.add(inbox)
        await session.flush()

        # Seed setting
        setting = SystemSetting(
            key="feature_flags",
            category="features",
            description="Feature toggles",
            value={"gemini_ai_enabled": True, "maintenance_mode": False},
            updated_by="system_init",
        )
        session.add(setting)

        # Seed domain
        domain = Domain(
            id=uuid.uuid4(),
            domain="tempmail.dev",
            is_system_domain=True,
            is_verified=True,
            verification_token="token123",
            health_status="healthy",
        )
        session.add(domain)

        await session.commit()

        return {
            "free_plan": free_plan,
            "biz_plan": biz_plan,
            "reg_user": reg_user,
            "admin_user": admin_user,
            "inbox": inbox,
            "domain": domain,
        }


class TestAdminSecurityAccessControl:
    async def test_unauthenticated_request_rejected(self, client: AsyncClient):
        res = await client.get("/api/v1/admin/dashboard")
        assert res.status_code == 401

    async def test_regular_user_forbidden(self, client: AsyncClient, seed_data):
        token = create_access_token(seed_data["reg_user"].id, seed_data["reg_user"].email)
        res = await client.get(
            "/api/v1/admin/dashboard",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 403
        assert "Administrator access required" in res.json()["detail"]


class TestAdminOperationsModules:
    @pytest_asyncio.fixture(autouse=True)
    def setup_admin_token(self, seed_data):
        self.admin_user = seed_data["admin_user"]
        self.admin_token = create_access_token(self.admin_user.id, self.admin_user.email)
        self.headers = {"Authorization": f"Bearer {self.admin_token}"}

    async def test_module_1_dashboard_stats(self, client: AsyncClient):
        res = await client.get("/api/v1/admin/dashboard", headers=self.headers)
        assert res.status_code == 200
        data = res.json()
        assert "total_inboxes" in data
        assert "total_messages" in data
        assert "total_users" in data
        assert "paid_subscribers" in data
        assert "total_storage_bytes" in data
        assert data["worker_status"] == "healthy"

    async def test_module_2_domain_management(self, client: AsyncClient):
        # List domains
        res = await client.get("/api/v1/admin/domains", headers=self.headers)
        assert res.status_code == 200
        domains = res.json()
        assert len(domains) >= 1

        # Create domain
        res_create = await client.post(
            "/api/v1/admin/domains",
            headers=self.headers,
            json={"domain": "admin-test.org", "is_system": True, "is_active": True},
        )
        assert res_create.status_code == 201
        new_domain = res_create.json()
        domain_id = new_domain["id"]
        assert new_domain["domain"] == "admin-test.org"

        # Update domain (toggle is_active)
        res_update = await client.patch(
            f"/api/v1/admin/domains/{domain_id}",
            headers=self.headers,
            json={"is_active": False},
        )
        assert res_update.status_code == 200
        assert res_update.json()["is_active"] is False

        # Delete domain
        res_del = await client.delete(
            f"/api/v1/admin/domains/{domain_id}",
            headers=self.headers,
        )
        assert res_del.status_code == 204

    async def test_module_3_mail_server_health(self, client: AsyncClient):
        res = await client.get("/api/v1/admin/mail-server/health", headers=self.headers)
        assert res.status_code == 200
        data = res.json()
        assert data["celery_status"] == "operational"
        assert "processed_24h" in data
        assert data["active_workers"] >= 1

    async def test_module_4_inbox_management_and_purge(self, client: AsyncClient, seed_data):
        inbox = seed_data["inbox"]
        # List inboxes
        res = await client.get("/api/v1/admin/inboxes", headers=self.headers)
        assert res.status_code == 200
        inboxes = res.json()
        assert len(inboxes) >= 1
        assert inboxes[0]["address"] == inbox.address
        assert "body" not in inboxes[0]  # Strict privacy constraint

        # Purge inbox
        res_purge = await client.delete(
            f"/api/v1/admin/inboxes/{inbox.id}",
            headers=self.headers,
        )
        assert res_purge.status_code == 200
        assert res_purge.json()["purged_count"] >= 0

    async def test_module_5_user_management(self, client: AsyncClient, seed_data):
        reg_user = seed_data["reg_user"]
        # List users
        res = await client.get("/api/v1/admin/users", headers=self.headers)
        assert res.status_code == 200
        users = res.json()
        assert len(users) >= 2

        # Suspend user
        res_suspend = await client.patch(
            f"/api/v1/admin/users/{reg_user.id}/status",
            headers=self.headers,
            json={"is_active": False},
        )
        assert res_suspend.status_code == 200
        assert res_suspend.json()["is_active"] is False

        # Upgrade user plan to pro
        res_plan = await client.patch(
            f"/api/v1/admin/users/{reg_user.id}/plan",
            headers=self.headers,
            json={"plan_name": "pro"},
        )
        assert res_plan.status_code == 200
        assert res_plan.json()["plan_type"] == "pro"

    async def test_module_6_plan_management(self, client: AsyncClient, seed_data):
        biz_plan = seed_data["biz_plan"]
        # List plans
        res = await client.get("/api/v1/admin/plans", headers=self.headers)
        assert res.status_code == 200
        plans = res.json()
        assert len(plans) >= 2

        # Update plan limits
        res_update = await client.patch(
            f"/api/v1/admin/plans/{biz_plan.id}",
            headers=self.headers,
            json={
                "max_inboxes": 150,
                "price_inr_monthly": 2499,
                "max_storage_bytes": 100 * 1024 * 1024 * 1024,
                "max_team_seats": 10,
                "api_rate_limit_per_min": 500,
                "secure_sharing_configurable": True,
            },
        )
        assert res_update.status_code == 200
        assert res_update.json()["max_inboxes"] == 150
        assert res_update.json()["price_inr_monthly"] == 2499
        assert res_update.json()["max_storage_bytes"] == 100 * 1024 * 1024 * 1024
        assert res_update.json()["max_team_seats"] == 10
        assert res_update.json()["api_rate_limit_per_min"] == 500
        assert res_update.json()["secure_sharing_configurable"] is True

    async def test_module_7_api_key_administration(self, client: AsyncClient, seed_data, test_db):
        # Create an API key in test DB
        async with test_db() as session:
            key = ApiKey(
                id=uuid.uuid4(),
                user_id=seed_data["reg_user"].id,
                name="Production Test Key",
                key_prefix="tm_live_test123",
                key_hash="hash_placeholder_123",
                is_active=True,
            )
            session.add(key)
            await session.commit()
            key_id = key.id

        # List API keys
        res = await client.get("/api/v1/admin/api-keys", headers=self.headers)
        assert res.status_code == 200
        keys = res.json()
        assert len(keys) >= 1

        # Revoke API key
        res_rev = await client.delete(f"/api/v1/admin/api-keys/{key_id}", headers=self.headers)
        assert res_rev.status_code == 204

    async def test_module_8_abuse_and_security(self, client: AsyncClient, seed_data, test_db):
        async with test_db() as session:
            report = AbuseReport(
                id=uuid.uuid4(),
                reported_inbox_id=seed_data["inbox"].id,
                report_type="phishing",
                description="Simulated spam inbox",
                status="open",
            )
            session.add(report)
            await session.commit()
            report_id = report.id

        # List abuse reports
        res = await client.get("/api/v1/admin/abuse-reports", headers=self.headers)
        assert res.status_code == 200
        reports = res.json()
        assert len(reports) >= 1

        # Action abuse report and freeze inbox
        res_action = await client.patch(
            f"/api/v1/admin/abuse-reports/{report_id}",
            headers=self.headers,
            json={"status": "resolved", "action_taken": "Froze malicious inbox", "freeze_inbox": True},
        )
        assert res_action.status_code == 200
        assert res_action.json()["status"] == "resolved"

    async def test_module_9_and_10_storage_and_cleanup(self, client: AsyncClient, seed_data, test_db):
        # Seed an orphan attachment (points to non-existent message)
        async with test_db() as session:
            orphan = Attachment(
                id=uuid.uuid4(),
                message_id=uuid.uuid4(),
                original_filename="orphan_receipt.pdf",
                content_type="application/pdf",
                size_bytes=4096,
                object_key="attachments/orphan_receipt.pdf",
            )
            session.add(orphan)
            await session.commit()

        # Get storage stats
        res_stats = await client.get("/api/v1/admin/storage", headers=self.headers)
        assert res_stats.status_code == 200
        stats = res_stats.json()
        assert stats["total_attachments"] >= 1
        assert stats["orphan_attachments"] >= 1

        # Trigger cleanup
        res_clean = await client.post("/api/v1/admin/storage/cleanup", headers=self.headers)
        assert res_clean.status_code == 200
        clean_data = res_clean.json()
        assert clean_data["deleted_count"] >= 1
        assert clean_data["bytes_reclaimed"] >= 4096

    async def test_module_11_system_settings_and_feature_flags(self, client: AsyncClient):
        # List settings
        res = await client.get("/api/v1/admin/settings", headers=self.headers)
        assert res.status_code == 200
        settings = res.json()
        assert len(settings) >= 1

        # Update setting
        res_update = await client.put(
            "/api/v1/admin/settings/feature_flags",
            headers=self.headers,
            json={"value": {"gemini_ai_enabled": False, "maintenance_mode": True}, "description": "Updated in test"},
        )
        assert res_update.status_code == 200
        assert res_update.json()["value"]["gemini_ai_enabled"] is False

    async def test_module_12_audit_trail(self, client: AsyncClient):
        # Trigger an action that writes to audit log (e.g. create domain)
        await client.post(
            "/api/v1/admin/domains",
            headers=self.headers,
            json={"domain": "audit-test-domain.io", "is_system": True, "is_active": True},
        )

        # List audit logs
        res = await client.get("/api/v1/admin/audit-logs", headers=self.headers)
        assert res.status_code == 200
        logs = res.json()
        assert len(logs) >= 1
        assert any(l["action"] == "domain.create" for l in logs)

    async def test_module_2b_domain_plan_assignment_and_mail_creation(self, client: AsyncClient, seed_data):
        # 1. Admin creates a Pro-only system domain
        res_create = await client.post(
            "/api/v1/admin/domains",
            headers=self.headers,
            json={
                "domain": "pro-only-mail.io",
                "is_system": True,
                "is_active": True,
                "is_clean_pool": True,
                "allowed_plans": ["pro"],
            },
        )
        assert res_create.status_code == 201
        created = res_create.json()
        dom_id = created["id"]
        assert created["allowed_plans"] == ["pro"]
        assert created["is_clean_pool"] is True

        # 2. Public/Free domain list & creation reject pro-only domain
        pub_res = await client.get("/api/v1/inboxes/domains")
        assert pub_res.status_code == 200
        assert "pro-only-mail.io" not in [d["domain"] for d in pub_res.json()]

        guest_reject = await client.post("/api/v1/inboxes", json={"domain": "pro-only-mail.io"})
        assert guest_reject.status_code == 403

        # 3. Free-plan user cannot see or create mail on pro-only domain
        reg_token = create_access_token(seed_data["reg_user"].id, seed_data["reg_user"].email)
        reg_headers = {"Authorization": f"Bearer {reg_token}"}
        reg_shield = await client.get("/api/v1/users/me/privacy-shield", headers=reg_headers)
        assert reg_shield.status_code == 200
        assert "pro-only-mail.io" not in [d["domain"] for d in reg_shield.json()["available_domains"]]

        reg_create = await client.post(
            "/api/v1/users/me/inboxes",
            headers=reg_headers,
            json={"domain": "pro-only-mail.io"},
        )
        assert reg_create.status_code == 403

        # 4. Pro-plan user sees pro-only domain, creates inbox, and Postfix validates recipient
        pro_shield = await client.get("/api/v1/users/me/privacy-shield", headers=self.headers)
        assert pro_shield.status_code == 200
        assert "pro-only-mail.io" in [d["domain"] for d in pro_shield.json()["available_domains"]]

        pro_inbox = await client.post(
            "/api/v1/users/me/inboxes",
            headers=self.headers,
            json={"domain": "pro-only-mail.io", "custom_alias": "vipbox"},
        )
        assert pro_inbox.status_code == 201
        assert pro_inbox.json()["address"] == "vipbox@pro-only-mail.io"

        val_res = await client.post("/internal/validate-recipient", json={"address": "vipbox@pro-only-mail.io"})
        assert val_res.status_code == 200
        assert val_res.json()["valid"] is True

        # 5. Admin assigns Free Plan to pro-only-mail.io -> public guest can now create mail on it
        res_patch = await client.patch(
            f"/api/v1/admin/domains/{dom_id}",
            headers=self.headers,
            json={"allowed_plans": ["free", "pro"]},
        )
        assert res_patch.status_code == 200
        assert res_patch.json()["allowed_plans"] == ["free", "pro"]

        pub_res2 = await client.get("/api/v1/inboxes/domains")
        assert "pro-only-mail.io" in [d["domain"] for d in pub_res2.json()]

        guest_ok = await client.post("/api/v1/inboxes", json={"domain": "pro-only-mail.io"})
        assert guest_ok.status_code == 201
        assert guest_ok.json()["address"].endswith("@pro-only-mail.io")

    async def test_module_2c_public_site_domain_blocked_from_temp_mail(self, client: AsyncClient, monkeypatch):
        from config import get_settings
        from services.privacy_shield_service import is_public_site_domain

        cfg = get_settings()
        monkeypatch.setattr(cfg, "public_site_domains", ["techrockers.com", "www.techrockers.com"])
        assert is_public_site_domain("techrockers.com", cfg) is True
        assert is_public_site_domain("www.techrockers.com", cfg) is True
        assert is_public_site_domain("dropmail-users.net", cfg) is False

        res_block = await client.post(
            "/api/v1/admin/domains",
            headers=self.headers,
            json={"domain": "techrockers.com", "is_system": True, "is_active": True},
        )
        assert res_block.status_code == 400
        assert "public website domain" in res_block.json()["detail"].lower()
