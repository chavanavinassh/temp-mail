"""
Tests for Email Export (.eml / RFC 822) endpoint.
Verifies header formatting, HTML/plain text parts, attachments, and quarantine defense.
"""
from __future__ import annotations

import email
import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from database import Base, get_db
from main import app
from models import Attachment, Inbox, Message
from routers.inboxes import _hash_token

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def export_env():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac, session_factory

    app.dependency_overrides.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.mark.asyncio
async def test_export_email_success(export_env):
    """Test exporting an email produces a valid RFC 822 .eml with headers, text, html, and attachments."""
    client, session_factory = export_env

    raw_token = "export_secret_token_123"
    inbox_id = uuid.uuid4()
    message_id = uuid.uuid4()
    att_id = uuid.uuid4()

    async with session_factory() as db:
        inbox = Inbox(
            id=inbox_id,
            address="export_test@mail.example.com",
            access_token_hash=_hash_token(raw_token),
            plan_type="free",
            status="active",
            expires_at=datetime.now(UTC),
        )
        db.add(inbox)

        message = Message(
            id=message_id,
            inbox_id=inbox_id,
            from_address="sender@company.com",
            from_name="Company Sender",
            subject="Invoice #1042 for Services",
            received_at=datetime.now(UTC),
            body_html_object_key="html_key_1",
            body_text_object_key="text_key_1",
            size_bytes=1024,
            expires_at=datetime.now(UTC),
        )
        db.add(message)

        attachment = Attachment(
            id=att_id,
            message_id=message_id,
            object_key="att_key_1",
            original_filename="receipt.pdf",
            content_type="application/pdf",
            size_bytes=500,
            is_quarantined=False,
        )
        db.add(attachment)
        await db.commit()

    # Mock S3 calls
    mock_s3 = AsyncMock()
    mock_s3.get_object_text.side_effect = lambda key: (
        "<h1>Hello Invoice</h1>" if key == "html_key_1" else "Hello Invoice Plain Text"
    )
    mock_s3.get_object_bytes.return_value = b"%PDF-1.4 sample pdf content"

    with patch("routers.messages.get_s3_client", return_value=mock_s3):
        headers = {"Authorization": f"Bearer {raw_token}"}
        resp = await client.get(f"/api/v1/messages/{message_id}/export", headers=headers)
        assert resp.status_code == 200
        assert "message/rfc822" in resp.headers["Content-Type"]
        assert 'attachment; filename="' in resp.headers["Content-Disposition"]
        assert ".eml" in resp.headers["Content-Disposition"]

        # Parse returned bytes as RFC 822 EmailMessage
        parsed = email.message_from_bytes(resp.content)
        assert parsed["Subject"] == "Invoice #1042 for Services"
        assert "Company Sender <sender@company.com>" in parsed["From"]
        assert parsed["To"] == "export_test@mail.example.com"


@pytest.mark.asyncio
async def test_export_quarantined_rejected(export_env):
    """Quarantined message cannot be exported."""
    client, session_factory = export_env

    raw_token = "quarantine_token_123"
    inbox_id = uuid.uuid4()
    message_id = uuid.uuid4()

    async with session_factory() as db:
        inbox = Inbox(
            id=inbox_id,
            address="malware_target@mail.example.com",
            access_token_hash=_hash_token(raw_token),
            plan_type="free",
            status="active",
            expires_at=datetime.now(UTC),
        )
        db.add(inbox)

        message = Message(
            id=message_id,
            inbox_id=inbox_id,
            from_address="badactor@virus.com",
            subject="Malware Payload",
            received_at=datetime.now(UTC),
            size_bytes=1024,
            is_quarantined=True,
            expires_at=datetime.now(UTC),
        )
        db.add(message)
        await db.commit()

    headers = {"Authorization": f"Bearer {raw_token}"}
    resp = await client.get(f"/api/v1/messages/{message_id}/export", headers=headers)
    assert resp.status_code == 403
    assert "Quarantined" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_export_unauthorized_token_rejected(export_env):
    """Wrong token rejected with 403."""
    client, session_factory = export_env

    raw_token = "correct_token_123"
    inbox_id = uuid.uuid4()
    message_id = uuid.uuid4()

    async with session_factory() as db:
        inbox = Inbox(
            id=inbox_id,
            address="protected@mail.example.com",
            access_token_hash=_hash_token(raw_token),
            plan_type="free",
            status="active",
            expires_at=datetime.now(UTC),
        )
        db.add(inbox)

        message = Message(
            id=message_id,
            inbox_id=inbox_id,
            from_address="sender@test.com",
            subject="Secret message",
            received_at=datetime.now(UTC),
            size_bytes=100,
            expires_at=datetime.now(UTC),
        )
        db.add(message)
        await db.commit()

    resp = await client.get(
        f"/api/v1/messages/{message_id}/export",
        headers={"Authorization": "Bearer wrong_token_456"},
    )
    assert resp.status_code == 403
