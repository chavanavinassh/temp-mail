"""
Tests for CERT-In 180-Day ICT Log Retention Guard.
Verifies that audit_logs and security_events are strictly preserved for >= 180 days.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from database import Base
from models import AuditLog, SecurityEvent
from workers.expiry_worker import CERTIN_MINIMUM_RETENTION_DAYS, prune_audit_logs

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest.mark.asyncio
async def test_certin_retention_guard_rejects_sub_180_days():
    """Verify prune_audit_logs refuses to run if retention is configured below 180 days."""
    with pytest.raises(ValueError, match="CERT-In compliance requires minimum 180 days"):
        await prune_audit_logs(min_age_days=90)

    with pytest.raises(ValueError, match="CERT-In compliance requires minimum 180 days"):
        await prune_audit_logs(min_age_days=179)


@pytest.mark.asyncio
async def test_certin_preserves_logs_within_180_days():
    """Verify logs younger than 180 days are never deleted."""
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    now = datetime.now(UTC)

    with patch("workers.expiry_worker.AsyncSessionLocal", session_factory):
        async with session_factory() as session:
            # 1. Recent log (1 day ago)
            recent_audit = AuditLog(
                id=uuid.uuid4(),
                action="test_action_recent",
                created_at=now - timedelta(days=1),
                event_metadata={},
            )
            recent_sec = SecurityEvent(
                id=uuid.uuid4(),
                event_type="test_sec_recent",
                created_at=now - timedelta(days=1),
                details={},
            )

            # 2. Mid-range log (90 days ago) - strictly protected by CERT-In
            mid_audit = AuditLog(
                id=uuid.uuid4(),
                action="test_action_mid",
                created_at=now - timedelta(days=90),
                event_metadata={},
            )
            mid_sec = SecurityEvent(
                id=uuid.uuid4(),
                event_type="test_sec_mid",
                created_at=now - timedelta(days=90),
                details={},
            )

            # 3. Old log (200 days ago) - eligible for archival/pruning
            old_audit = AuditLog(
                id=uuid.uuid4(),
                action="test_action_old",
                created_at=now - timedelta(days=200),
                event_metadata={},
            )
            old_sec = SecurityEvent(
                id=uuid.uuid4(),
                event_type="test_sec_old",
                created_at=now - timedelta(days=200),
                details={},
            )

            session.add_all([recent_audit, recent_sec, mid_audit, mid_sec, old_audit, old_sec])
            await session.commit()

        # Execute pruning with standard statutory threshold (180 days)
        result = await prune_audit_logs(min_age_days=CERTIN_MINIMUM_RETENTION_DAYS)

        assert result["audit_logs_pruned"] == 1
        assert result["security_events_pruned"] == 1
        assert result["retention_days"] == 180

        # Verify only the >180-day records were removed
        async with session_factory() as session:
            remaining_audits = (await session.execute(select(AuditLog))).scalars().all()
            audit_ids = {a.id for a in remaining_audits}
            assert recent_audit.id in audit_ids
            assert mid_audit.id in audit_ids
            assert old_audit.id not in audit_ids

            remaining_sec = (await session.execute(select(SecurityEvent))).scalars().all()
            sec_ids = {s.id for s in remaining_sec}
            assert recent_sec.id in sec_ids
            assert mid_sec.id in sec_ids
            assert old_sec.id not in sec_ids

    await engine.dispose()
