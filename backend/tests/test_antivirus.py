"""
Tests for ClamAV antivirus scanning and attachment quarantine integration.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from database import Base
from models import Attachment, Inbox, Message, SecurityEvent
from security.antivirus import (
    async_scan_bytes,
    parse_clamd_response,
    scan_bytes,
)
from workers.email_processor import _async_process

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


class TestClamdProtocolParser:
    def test_parse_clean(self):
        assert parse_clamd_response("stream: OK\n") == (False, "")
        assert parse_clamd_response("stream: OK") == (False, "")

    def test_parse_infected(self):
        infected, virus = parse_clamd_response("stream: Win.Test.EICAR_HDB-1 FOUND\n")
        assert infected is True
        assert virus == "Win.Test.EICAR_HDB-1"

    def test_parse_infected_multitoken(self):
        infected, virus = parse_clamd_response("stream: Exploit.Doc.Trojan.Generic-123 FOUND\n")
        assert infected is True
        assert virus == "Exploit.Doc.Trojan.Generic-123"

    def test_parse_error(self):
        assert parse_clamd_response("stream: File size limit exceeded ERROR\n") == (False, "")

    def test_parse_empty(self):
        assert parse_clamd_response("") == (False, "")


@pytest.mark.asyncio
async def test_antivirus_disabled_fallback():
    assert scan_bytes(b"some content") == (False, "")
    assert await async_scan_bytes(b"some content") == (False, "")


@pytest.mark.asyncio
async def test_email_processor_quarantines_infected_attachment():
    """Verify that infected attachments are quarantined, scan_status='infected', and security event recorded."""
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    inbox_id = uuid.uuid4()
    inbox_addr = "viruscheck@mail.example.com"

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

    # Raw MIME email with an attachment
    raw_email = (
        b"From: sender@example.com\r\n"
        b"To: viruscheck@mail.example.com\r\n"
        b"Subject: Test with Attachment\r\n"
        b"Message-ID: <virus123@example.com>\r\n"
        b"Content-Type: multipart/mixed; boundary=\"BOUNDARY\"\r\n"
        b"\r\n"
        b"--BOUNDARY\r\n"
        b"Content-Type: text/plain\r\n"
        b"\r\n"
        b"Here is an attached file.\r\n"
        b"--BOUNDARY\r\n"
        b"Content-Type: application/octet-stream; name=\"eicar.com\"\r\n"
        b"Content-Disposition: attachment; filename=\"eicar.com\"\r\n"
        b"\r\n"
        b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*\r\n"
        b"--BOUNDARY--\r\n"
    )

    mock_s3 = MagicMock()
    mock_s3.body_text_key.return_value = "key/text"
    mock_s3.body_html_key.return_value = "key/html"
    mock_s3.attachment_key.return_value = "key/attachment"
    mock_s3.put_object.return_value = None

    async def mock_scan(data: bytes, **kwargs):
        # Return infected if contains EICAR
        if b"EICAR" in data:
            return True, "Eicar-Test-Signature"
        return False, ""

    with patch("workers.email_processor.AsyncSessionLocal", session_factory), \
         patch("workers.email_processor.get_s3_client", return_value=mock_s3), \
         patch("workers.email_processor.async_scan_bytes", side_effect=mock_scan):

        await _async_process(raw_email, inbox_addr)

    # Verify attachment is quarantined in DB
    async with session_factory() as session:
        att_res = await session.execute(select(Attachment))
        attachments = list(att_res.scalars().all())
        assert len(attachments) == 1
        att = attachments[0]
        assert att.scan_status == "infected"
        assert att.is_quarantined is True
        assert att.original_filename == "eicar.com"

        # Verify message is marked is_quarantined = True
        msg_res = await session.execute(select(Message).where(Message.inbox_id == inbox_id))
        msg = msg_res.scalar_one_or_none()
        assert msg is not None
        assert msg.is_quarantined is True

        # Verify critical SecurityEvent was logged
        sec_res = await session.execute(
            select(SecurityEvent).where(SecurityEvent.event_type == "malware_detected")
        )
        sec = sec_res.scalar_one_or_none()
        assert sec is not None
        assert sec.severity == "critical"
        assert sec.details["virus_name"] == "Eicar-Test-Signature"

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()
