"""
Tests for expiry cleanup logic.
Verifies that expired inboxes are marked as deleted and S3 objects are pruned.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from database import Base
from models import Inbox
from workers.expiry_worker import _async_cleanup

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture
def mock_s3():
    with patch("workers.expiry_worker.get_s3_client") as mock:
        client = MagicMock()
        client.delete_objects_by_prefix.return_value = 2
        mock.return_value = client
        yield client


@pytest.mark.asyncio
async def test_expiry_cleanup_marks_inbox_deleted(mock_s3):
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    with patch("workers.expiry_worker.AsyncSessionLocal", session_factory):
        # Insert an expired inbox
        async with session_factory() as session:
            expired_inbox = Inbox(
                id=uuid.uuid4(),
                address="expired@mail.example.com",
                access_token_hash="fakehash",
                plan_type="free",
                status="active",
                region="in-1",
                expires_at=datetime.now(UTC) - timedelta(minutes=5),
            )
            # Insert an active (non-expired) inbox
            active_inbox = Inbox(
                id=uuid.uuid4(),
                address="active@mail.example.com",
                access_token_hash="fakehash2",
                plan_type="free",
                status="active",
                region="in-1",
                expires_at=datetime.now(UTC) + timedelta(minutes=10),
            )
            session.add_all([expired_inbox, active_inbox])
            await session.commit()

        # Run cleanup
        result = await _async_cleanup()
        assert result["cleaned"] == 1
        assert result["errors"] == 0

        # Verify status in database
        async with session_factory() as session:
            res_expired = await session.execute(
                select(Inbox).where(Inbox.id == expired_inbox.id)
            )
            updated_expired = res_expired.scalar_one()
            assert updated_expired.status == "deleted"

            res_active = await session.execute(
                select(Inbox).where(Inbox.id == active_inbox.id)
            )
            updated_active = res_active.scalar_one()
            assert updated_active.status == "active"

        # Verify S3 delete was called for expired inbox prefix
        mock_s3.delete_objects_by_prefix.assert_called_once_with(f"in-1/{expired_inbox.id}/")

    await engine.dispose()
