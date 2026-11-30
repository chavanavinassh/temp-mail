"""
WebSocket router for real-time live inbox notifications.

Security & Privacy Constraints:
- Connection Handshake: Validates Bearer token / inbox token before upgrading.
- Public inboxes: Verified against SHA-256 access_token_hash.
- Private inboxes: Verified against JWT access token and user ownership.
- Message Broadcast: Only limited metadata is emitted (ID, sender, subject, date, flags).
  NEVER emits full email bodies, attachments, or OTP strings.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any

import redis.asyncio as aioredis
import structlog
from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.security import decode_access_token
from config import get_settings
from database import get_db
from models import Inbox
from routers.inboxes import _hash_token

logger = structlog.get_logger(__name__)
router = APIRouter()
settings = get_settings()

_redis_client: aioredis.Redis | None = None
_redis_retry_after: float = 0.0


def get_redis_client() -> aioredis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = aioredis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=0.25,
            socket_timeout=1.0,
        )
    return _redis_client


async def broadcast_inbox_event(
    inbox_id: uuid.UUID,
    event_type: str,
    metadata_payload: dict[str, Any],
) -> None:
    """
    Publish a notification event to the Redis channel for the given inbox.
    metadata_payload must NEVER contain raw body content or OTP values.
    """
    import time

    global _redis_retry_after
    now = time.monotonic()
    if now < _redis_retry_after:
        return

    channel = f"channel:inbox:{inbox_id}"
    message = json.dumps({"event": event_type, "data": metadata_payload})
    try:
        r = get_redis_client()
        await r.publish(channel, message)
        _redis_retry_after = 0.0
    except Exception as exc:
        _redis_retry_after = now + 30.0
        logger.warning("redis_publish_failed", channel=channel, error=str(exc))


async def broadcast_org_event(
    org_user_id: uuid.UUID,
    event_type: str,
    metadata_payload: dict[str, Any],
) -> None:
    """Publish a real-time metadata notification to the org-wide Pro firehose channel."""
    import time

    global _redis_retry_after
    now = time.monotonic()
    if now < _redis_retry_after:
        return

    channel = f"channel:org:{org_user_id}"
    message = json.dumps({"event": event_type, "data": metadata_payload})
    try:
        r = get_redis_client()
        await r.publish(channel, message)
        _redis_retry_after = 0.0
    except Exception as exc:
        _redis_retry_after = now + 30.0
        logger.warning("redis_org_publish_failed", channel=channel, error=str(exc))


async def _authorize_ws_connection(
    inbox_id: uuid.UUID,
    token: str,
    db: AsyncSession,
) -> Inbox:
    """Authenticate WebSocket handshake before accept."""
    result = await db.execute(select(Inbox).where(Inbox.id == inbox_id))
    inbox = result.scalar_one_or_none()
    if not inbox or inbox.status in ("expired", "deleted"):
        raise ValueError("Inbox not found or expired")

    if inbox.user_id is None:
        # Public inbox
        if _hash_token(token) != inbox.access_token_hash:
            raise ValueError("Invalid public inbox token")
    else:
        # Private user inbox
        payload = decode_access_token(token)
        if payload.get("sub") != str(inbox.user_id):
            raise ValueError("Unauthorized access to private inbox")

    return inbox


@router.websocket("/ws/inboxes/{inbox_id}")
async def inbox_websocket_endpoint(
    websocket: WebSocket,
    inbox_id: uuid.UUID,
    token: str = Query(...),
    db: AsyncSession = Depends(get_db),
) -> None:
    # 1. Authorize handshake
    try:
        await _authorize_ws_connection(inbox_id, token, db)
    except Exception as err:
        logger.warning("ws_auth_failed", inbox_id=str(inbox_id), error=str(err))
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    channel = f"channel:inbox:{inbox_id}"
    r = get_redis_client()
    pubsub = r.pubsub()
    await pubsub.subscribe(channel)

    logger.info("ws_client_connected", inbox_id=str(inbox_id))

    async def _redis_reader():
        try:
            async for message in pubsub.listen():
                if message and message.get("type") == "message":
                    data = message.get("data")
                    if isinstance(data, str):
                        await websocket.send_text(data)
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.warning("ws_redis_reader_error", error=str(exc))

    reader_task = asyncio.create_task(_redis_reader())

    try:
        while True:
            # Handle incoming ping / client messages
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        logger.info("ws_client_disconnected", inbox_id=str(inbox_id))
    except Exception as exc:
        logger.warning("ws_connection_error", inbox_id=str(inbox_id), error=str(exc))
    finally:
        reader_task.cancel()
        try:
            await pubsub.unsubscribe(channel)
            await pubsub.close()
        except Exception as exc:
            logger.debug("ws_cleanup_error", error=str(exc))


@router.websocket("/ws/org")
async def org_firehose_websocket_endpoint(
    websocket: WebSocket,
    token: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Pro Developer real-time workspace WebSocket firehose (`wss://.../api/v1/ws/org`).
    Validates Origin header against configured allowlist (when browser-supplied) and
    authenticates via X-API-Key header, Authorization header, or first auth message.
    """
    origin = websocket.headers.get("origin")
    if origin and origin not in settings.app_allowed_origins:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    raw_cred = (
        websocket.headers.get("x-api-key")
        or (websocket.headers.get("authorization", "")[7:] if websocket.headers.get("authorization", "").startswith("Bearer ") else None)
        or token
    )

    await websocket.accept()
    if not raw_cred:
        try:
            first_msg = await asyncio.wait_for(websocket.receive_text(), timeout=5.0)
            parsed = json.loads(first_msg)
            raw_cred = parsed.get("api_key") or parsed.get("token")
        except Exception:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

    user = None
    try:
        if raw_cred and str(raw_cred).startswith("tm_live_"):
            from auth.api_key_auth import authenticate_api_key
            user = await authenticate_api_key(str(raw_cred), db)
        elif raw_cred:
            from models import User
            from sqlalchemy.orm import selectinload

            payload = decode_access_token(str(raw_cred))
            sub = payload.get("sub")
            if sub:
                res = await db.execute(select(User).options(selectinload(User.plan)).where(User.id == uuid.UUID(sub)))
                user = res.scalar_one_or_none()
    except Exception:
        user = None

    from billing.features import plan_has_feature

    if not user or not user.plan or not plan_has_feature(user.plan, "org_firehose_ws"):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    channel = f"channel:org:{user.id}"
    r = get_redis_client()
    pubsub = r.pubsub()
    await pubsub.subscribe(channel)

    async def _org_reader():
        try:
            async for message in pubsub.listen():
                if message and message.get("type") == "message":
                    data = message.get("data")
                    if isinstance(data, str):
                        await websocket.send_text(data)
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.warning("ws_org_reader_error", error=str(exc))

    reader_task = asyncio.create_task(_org_reader())
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        pass
    finally:
        reader_task.cancel()
        try:
            await pubsub.unsubscribe(channel)
            await pubsub.close()
        except Exception:
            pass
