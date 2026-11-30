"""
Tests for Rspamd spam scanner and email rejection / flagging integration.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from config import get_settings
from database import Base
from models import Inbox, Message, SecurityEvent
from security.spam_scanner import (
    _process_rspamd_result,
    async_scan_email,
    scan_email,
)
from workers.email_processor import _async_process

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


class TestRspamdProcessing:
    def test_clean_message_scoring(self):
        settings = get_settings()
        data = {
            "score": 1.5,
            "action": "no action",
            "symbols": {"SPF_PASS": {"score": -0.5}},
        }
        res = _process_rspamd_result(data, settings)
        assert res["score"] == 1.5
        assert res["is_spam"] is False
        assert res["is_rejected"] is False
        assert "SPF_PASS" in res["symbols"]

    def test_spam_flagged_scoring(self):
        settings = get_settings()
        data = {
            "score": 7.2,
            "action": "add header",
            "symbols": {"BAYES_SPAM": {"score": 5.0}},
        }
        res = _process_rspamd_result(data, settings)
        assert res["score"] == 7.2
        assert res["is_spam"] is True
        assert res["is_rejected"] is False

    def test_spam_rejected_scoring(self):
        settings = get_settings()
        data = {
            "score": 16.5,
            "action": "reject",
            "symbols": {"PHISHING": {"score": 10.0}},
        }
        res = _process_rspamd_result(data, settings)
        assert res["score"] == 16.5
        assert res["is_spam"] is True
        assert res["is_rejected"] is True

    def test_disabled_scanner_returns_defaults(self):
        res = scan_email(b"dummy email")
        assert res["score"] == 0.0
        assert res["is_spam"] is False
        assert res["is_rejected"] is False


@pytest.mark.asyncio
async def test_async_scan_email_disabled():
    res = await async_scan_email(b"dummy email")
    assert res["score"] == 0.0
    assert res["is_spam"] is False
    assert res["is_rejected"] is False


@pytest.mark.asyncio
async def test_email_processor_rejects_high_spam():
    """Verify that emails with score >= 15.0 are rejected and not stored in DB."""
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    inbox_id = uuid.uuid4()
    inbox_addr = "spamtest@mail.example.com"

    async with session_factory() as session:
        inbox = Inbox(
            id=inbox_id,
            address=inbox_addr,
            access_token_hash="fakehash",
            plan_type="free",
            status="active",
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        session.add(inbox)
        await session.commit()

    raw_email = (
        b"From: spammer@bad.org\r\n"
        b"To: spamtest@mail.example.com\r\n"
        b"Subject: Buy cheap crypto\r\n"
        b"Message-ID: <spam123@bad.org>\r\n"
        b"\r\n"
        b"Click this suspicious link now!"
    )

    fake_spam_result = {
        "score": 18.0,
        "is_spam": True,
        "is_rejected": True,
        "action": "reject",
        "symbols": ["BAD_REP", "PHISH"],
    }

    with patch("workers.email_processor.AsyncSessionLocal", session_factory), \
         patch("workers.email_processor.async_scan_email", new_callable=AsyncMock) as mock_scan:
        mock_scan.return_value = fake_spam_result

        result = await _async_process(raw_email, inbox_addr)

        assert result["status"] == "rejected"
        assert result["reason"] == "spam_rejected"

    # Verify no message was saved, but SecurityEvent was recorded
    async with session_factory() as session:
        msg_res = await session.execute(select(Message).where(Message.inbox_id == inbox_id))
        assert msg_res.scalar_one_or_none() is None

        sec_res = await session.execute(
            select(SecurityEvent).where(SecurityEvent.event_type == "spam_rejected")
        )
        sec_event = sec_res.scalar_one_or_none()
        assert sec_event is not None
        assert sec_event.severity == "high"
        assert sec_event.details["score"] == 18.0

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.mark.asyncio
async def test_email_processor_flags_moderate_spam():
    """Verify that emails with score between 6.0 and 15.0 are stored but flagged is_spam=True."""
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    inbox_id = uuid.uuid4()
    inbox_addr = "flagtest@mail.example.com"

    async with session_factory() as session:
        inbox = Inbox(
            id=inbox_id,
            address=inbox_addr,
            access_token_hash="fakehash",
            plan_type="free",
            status="active",
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        session.add(inbox)
        await session.commit()

    raw_email = (
        b"From: newsletter@news.org\r\n"
        b"To: flagtest@mail.example.com\r\n"
        b"Subject: Weekly newsletter\r\n"
        b"Message-ID: <flag456@news.org>\r\n"
        b"\r\n"
        b"Here is the newsletter body"
    )

    fake_spam_result = {
        "score": 8.0,
        "is_spam": True,
        "is_rejected": False,
        "action": "add header",
        "symbols": ["NEWSLETTER"],
    }

    mock_s3 = MagicMock()
    mock_s3.body_html_key.return_value = "key/html"
    mock_s3.body_text_key.return_value = "key/text"
    mock_s3.put_object.return_value = None

    with patch("workers.email_processor.AsyncSessionLocal", session_factory), \
         patch("workers.email_processor.get_s3_client", return_value=mock_s3), \
         patch("workers.email_processor.async_scan_email", new_callable=AsyncMock) as mock_scan:
        mock_scan.return_value = fake_spam_result

        await _async_process(raw_email, inbox_addr)

    # Verify message was saved with is_spam = True
    async with session_factory() as session:
        msg_res = await session.execute(select(Message).where(Message.inbox_id == inbox_id))
        msg = msg_res.scalar_one_or_none()
        assert msg is not None
        assert msg.is_spam is True
        assert msg.spam_score == 8.0

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()
