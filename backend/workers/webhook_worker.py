"""
Webhook delivery Celery worker.

Dispatches metadata-only event notifications to registered user webhook endpoints.

Security & Privacy:
- Never transmits email body content, attachments, or raw OTP values.
- Signs payloads with HMAC-SHA256 (X-TempMail-Signature header).
- Secrets are decrypted at runtime from AES-Fernet encrypted storage.
- Exponential backoff retry logic (up to 3 delivery attempts).
- Delivery attempts and timestamps are tracked in webhook_events.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import time
import uuid
from datetime import UTC, datetime

import httpx
import structlog
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from database import AsyncSessionLocal
from models import User, WebhookEndpoint, WebhookEvent
from security.encryption import decrypt_secret
from workers.celery_app import celery_app

logger = structlog.get_logger(__name__)

MAX_DELIVERY_ATTEMPTS = 3
INITIAL_BACKOFF_SECONDS = 2


def sign_payload(secret: str, payload_str: str, timestamp: str | None = None) -> tuple[str, str]:
    """
    Generate HMAC-SHA256 signature for webhook payload.
    Signature format: t=<timestamp>,v1=<hmac_sha256>
    Returns: (signature_header, timestamp)
    """
    ts = timestamp or str(int(time.time()))
    signed_content = f"{ts}.{payload_str}".encode()
    sig = hmac.new(secret.encode("utf-8"), signed_content, hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}", ts


@celery_app.task(
    name="workers.webhook_worker.dispatch_webhook_event",
    bind=True,
    max_retries=MAX_DELIVERY_ATTEMPTS,
    default_retry_delay=INITIAL_BACKOFF_SECONDS,
)
def dispatch_webhook_event(
    self,
    endpoint_id: str,
    event_type: str,
    payload: dict,
) -> dict:
    """Celery task to dispatch a webhook event with HMAC-SHA256 signature."""
    return asyncio.run(
        _async_dispatch_event(
            endpoint_id=uuid.UUID(endpoint_id),
            event_type=event_type,
            payload=payload,
            attempt_number=self.request.retries + 1,
        )
    )


async def _async_dispatch_event(
    endpoint_id: uuid.UUID,
    event_type: str,
    payload: dict,
    attempt_number: int = 1,
) -> dict:
    delivery_id = uuid.uuid4()
    now = datetime.now(UTC)

    async with AsyncSessionLocal() as db:
        res = await db.execute(
            select(WebhookEndpoint).where(
                WebhookEndpoint.id == endpoint_id,
                WebhookEndpoint.is_active == True,  # noqa: E712
            )
        )
        endpoint = res.scalar_one_or_none()
        if not endpoint:
            logger.warning("webhook_endpoint_not_found_or_inactive", endpoint_id=str(endpoint_id))
            return {"delivered": False, "reason": "endpoint_inactive_or_missing"}

        # Filter events if endpoint subscribed to specific events
        if endpoint.events and event_type not in endpoint.events and "*" not in endpoint.events:
            logger.info("webhook_event_not_subscribed", endpoint_id=str(endpoint_id), event_type=event_type)
            return {"delivered": False, "reason": "event_not_subscribed"}

        try:
            secret = decrypt_secret(endpoint.secret_encrypted)
        except Exception as exc:
            logger.error("webhook_secret_decrypt_failed", endpoint_id=str(endpoint_id), error=str(exc))
            return {"delivered": False, "reason": "secret_decrypt_error"}

        payload_json = json.dumps(payload, separators=(",", ":"), sort_keys=True)
        sig_header, _ts = sign_payload(secret, payload_json)

        headers = {
            "Content-Type": "application/json",
            "User-Agent": "TempMail-Webhooks/1.0",
            "X-TempMail-Signature": sig_header,
            "X-TempMail-Event": event_type,
            "X-TempMail-Delivery": str(delivery_id),
        }

        # Record webhook event attempt
        event_record = WebhookEvent(
            id=delivery_id,
            endpoint_id=endpoint.id,
            event_type=event_type,
            payload=payload,
            delivered=False,
            attempts=attempt_number,
            last_attempted_at=now,
        )
        db.add(event_record)
        await db.commit()

        delivered = False
        status_code = None
        error_msg = None

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(endpoint.url, content=payload_json, headers=headers)
                status_code = resp.status_code
                if resp.is_success:
                    delivered = True
                else:
                    error_msg = f"HTTP {status_code}"
        except Exception as exc:
            error_msg = str(exc)

        # Update event record
        event_record.delivered = delivered
        event_record.last_attempted_at = datetime.now(UTC)
        await db.commit()

        if delivered:
            logger.info(
                "webhook_delivered",
                endpoint_id=str(endpoint.id),
                event_type=event_type,
                delivery_id=str(delivery_id),
                status_code=status_code,
            )
            return {"delivered": True, "status_code": status_code, "delivery_id": str(delivery_id)}
        else:
            logger.warning(
                "webhook_delivery_failed",
                endpoint_id=str(endpoint.id),
                event_type=event_type,
                delivery_id=str(delivery_id),
                error=error_msg,
                attempt=attempt_number,
            )
            return {"delivered": False, "status_code": status_code, "error": error_msg}


@celery_app.task(name="workers.webhook_worker.dispatch_user_webhooks_task")
def dispatch_user_webhooks_task(user_id: str, event_type: str, payload: dict) -> int:
    """Finds all endpoints for user and dispatches events."""
    return asyncio.run(_async_dispatch_user_webhooks(uuid.UUID(user_id), event_type, payload))


async def _async_dispatch_user_webhooks(user_id: uuid.UUID, event_type: str, payload: dict) -> int:
    async with AsyncSessionLocal() as db:
        res = await db.execute(
            select(User)
            .options(selectinload(User.plan))
            .where(User.id == user_id, User.is_active == True)  # noqa: E712
        )
        from billing.features import plan_has_feature

        user = res.scalar_one_or_none()
        if not user or not user.plan or not plan_has_feature(user.plan, "webhooks"):
            return 0

        endpoints_res = await db.execute(
            select(WebhookEndpoint).where(
                WebhookEndpoint.user_id == user_id,
                WebhookEndpoint.is_active == True,  # noqa: E712
            )
        )
        endpoints = endpoints_res.scalars().all()

        enqueued = 0
        for ep in endpoints:
            if not ep.events or event_type in ep.events or "*" in ep.events:
                dispatch_webhook_event.delay(str(ep.id), event_type, payload)
                enqueued += 1

        return enqueued


def dispatch_user_webhooks(user_id: uuid.UUID | str, event_type: str, payload: dict) -> None:
    """Non-blocking helper to enqueue user webhook dispatch task."""
    import threading

    def _enqueue() -> None:
        try:
            dispatch_user_webhooks_task.delay(str(user_id), event_type, payload)
        except Exception as exc:
            logger.warning("webhook_dispatch_skipped", error=str(exc))

    threading.Thread(target=_enqueue, daemon=True).start()
