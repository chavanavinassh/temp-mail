"""
Tests for WebSocket authentication, authorization, and handshake rules.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from auth.security import create_access_token
from database import Base
from models import Inbox
from routers.inboxes import _hash_token
from routers.websocket import _authorize_ws_connection

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def ws_test_db():
    engine = create_async_engine(TEST_DB_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    user_a_id = uuid.uuid4()
    public_inbox_id = uuid.uuid4()
    public_token = "valid-public-token"

    private_inbox_id = uuid.uuid4()
    private_token = "valid-private-token"

    async with session_factory() as db:
        pub_inbox = Inbox(
            id=public_inbox_id,
            address="public@mail.example.com",
            access_token_hash=_hash_token(public_token),
            status="active",
            region="in-1",
            expires_at=datetime.now(UTC) + timedelta(minutes=10),
        )
        priv_inbox = Inbox(
            id=private_inbox_id,
            address="private@mail.example.com",
            user_id=user_a_id,
            access_token_hash=_hash_token(private_token),
            status="active",
            region="in-1",
            expires_at=datetime.now(UTC) + timedelta(minutes=10),
        )
        db.add_all([pub_inbox, priv_inbox])
        await db.commit()

    yield {
        "session_factory": session_factory,
        "user_a_id": user_a_id,
        "public_inbox_id": public_inbox_id,
        "public_token": public_token,
        "private_inbox_id": private_inbox_id,
    }

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


class TestWebSocketAuth:
    async def test_ws_public_inbox_valid_token(self, ws_test_db):
        session_factory = ws_test_db["session_factory"]
        async with session_factory() as db:
            inbox = await _authorize_ws_connection(
                ws_test_db["public_inbox_id"],
                ws_test_db["public_token"],
                db,
            )
            assert inbox.id == ws_test_db["public_inbox_id"]

    async def test_ws_public_inbox_invalid_token(self, ws_test_db):
        session_factory = ws_test_db["session_factory"]
        async with session_factory() as db:
            with pytest.raises(ValueError, match="Invalid public inbox token"):
                await _authorize_ws_connection(
                    ws_test_db["public_inbox_id"],
                    "wrong-token",
                    db,
                )

    async def test_ws_private_inbox_valid_jwt(self, ws_test_db):
        session_factory = ws_test_db["session_factory"]
        jwt_token = create_access_token(
            user_id=ws_test_db["user_a_id"],
            email="usera@example.com",
        )
        async with session_factory() as db:
            inbox = await _authorize_ws_connection(
                ws_test_db["private_inbox_id"],
                jwt_token,
                db,
            )
            assert inbox.id == ws_test_db["private_inbox_id"]

    async def test_ws_private_inbox_wrong_user_jwt(self, ws_test_db):
        session_factory = ws_test_db["session_factory"]
        other_user_id = uuid.uuid4()
        other_jwt = create_access_token(
            user_id=other_user_id,
            email="other@example.com",
        )
        async with session_factory() as db:
            with pytest.raises(ValueError, match="Unauthorized access to private inbox"):
                await _authorize_ws_connection(
                    ws_test_db["private_inbox_id"],
                    other_jwt,
                    db,
                )
