"""
Webhooks router.

Allows users with eligible plans (webhook_access == True) to:
- Register HTTP webhook endpoints for real-time notifications.
- Retrieve signing secrets (shown ONCE at creation).
- Send test pings to verify endpoint connectivity and HMAC signature computation.
- View recent webhook delivery events.

Security:
- Secrets are encrypted at rest with AES-Fernet.
- Delivery payloads contain strictly metadata (no email body or raw OTPs).
"""
from __future__ import annotations

import datetime
import secrets
import time
import uuid

import httpx
import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.security import get_current_user
from database import get_db
from models import User, WebhookEndpoint, WebhookEvent
from schemas import (
    WebhookCreatedResponse,
    WebhookEndpointCreate,
    WebhookEndpointResponse,
    WebhookEventSummary,
    WebhookTestResponse,
)
from security.encryption import decrypt_secret, encrypt_secret
from services.audit_service import record_audit_event
from workers.webhook_worker import sign_payload

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/webhooks", tags=["Webhooks"])


@router.post(
    "",
    response_model=WebhookCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a webhook endpoint",
)
async def create_webhook_endpoint(
    request: Request,
    body: WebhookEndpointCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WebhookCreatedResponse:
    """
    Register a new webhook URL.
    The HMAC signing secret (whsec_...) is shown ONCE in this response.
    """
    from billing.features import plan_has_feature, plan_limit

    if not current_user.plan or not plan_has_feature(current_user.plan, "webhooks"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Webhook access is not enabled on your plan. Upgrade to Pro to configure webhooks.",
        )

    url_str = body.url.strip()
    if not (url_str.startswith("http://") or url_str.startswith("https://")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Webhook URL must begin with http:// or https://",
        )

    # Plan-driven webhook endpoint limit (Admin configurable, Pro default: 25, -1 = unlimited)
    max_endpoints = plan_limit(current_user.plan, "max_webhooks")
    if max_endpoints == 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Webhook quota is 0 for {current_user.plan.display_name}. Increase Max Active Webhooks in Admin.",
        )
    if max_endpoints > 0:
        count_res = await db.execute(
            select(func.count()).where(
                WebhookEndpoint.user_id == current_user.id,
                WebhookEndpoint.is_active == True,  # noqa: E712
            )
        )
        current_count = count_res.scalar() or 0
        if current_count >= max_endpoints:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Maximum number of active webhook endpoints ({max_endpoints}) reached. Delete an existing endpoint first.",
            )

    raw_secret = f"whsec_{secrets.token_hex(24)}"
    encrypted_secret = encrypt_secret(raw_secret)

    endpoint = WebhookEndpoint(
        user_id=current_user.id,
        url=url_str,
        secret_encrypted=encrypted_secret,
        events=body.events if body.events else ["message.received"],
        is_active=True,
    )
    db.add(endpoint)
    await db.flush()
    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="webhook.create",
        resource_type="webhook_endpoint",
        resource_id=str(endpoint.id),
        request=request,
        metadata={"events": endpoint.events},
    )
    await db.commit()
    await db.refresh(endpoint)

    logger.info("webhook_endpoint_created", user_id=str(current_user.id), endpoint_id=str(endpoint.id))

    return WebhookCreatedResponse(
        id=endpoint.id,
        url=endpoint.url,
        events=endpoint.events,
        is_active=endpoint.is_active,
        created_at=endpoint.created_at,
        secret=raw_secret,
    )


@router.get(
    "",
    response_model=list[WebhookEndpointResponse],
    summary="List webhook endpoints",
)
async def list_webhook_endpoints(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[WebhookEndpointResponse]:
    """List all registered webhook endpoints for the user."""
    from billing.features import plan_has_feature

    if not current_user.plan or not plan_has_feature(current_user.plan, "webhooks"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Webhook access is not enabled on your plan. Upgrade to Plus or Pro to configure webhooks.",
        )

    res = await db.execute(
        select(WebhookEndpoint)
        .where(
            WebhookEndpoint.user_id == current_user.id,
            WebhookEndpoint.is_active == True,  # noqa: E712
        )
        .order_by(WebhookEndpoint.created_at.desc())
    )
    endpoints = res.scalars().all()
    return [WebhookEndpointResponse.model_validate(ep) for ep in endpoints]


@router.delete(
    "/{endpoint_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a webhook endpoint",
)
async def delete_webhook_endpoint(
    endpoint_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a registered webhook endpoint."""
    res = await db.execute(
        select(WebhookEndpoint).where(
            WebhookEndpoint.id == endpoint_id,
            WebhookEndpoint.user_id == current_user.id,
        )
    )
    endpoint = res.scalar_one_or_none()
    if not endpoint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook endpoint not found")

    await db.delete(endpoint)
    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="webhook.delete",
        resource_type="webhook_endpoint",
        resource_id=str(endpoint_id),
    )
    await db.commit()
    logger.info("webhook_endpoint_deleted", user_id=str(current_user.id), endpoint_id=str(endpoint_id))


@router.post(
    "/{endpoint_id}/test",
    response_model=WebhookTestResponse,
    summary="Send a test ping event",
)
async def test_webhook_endpoint(
    endpoint_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WebhookTestResponse:
    """Sends a synchronous test ping to verify webhook URL connectivity and HMAC signature."""
    res = await db.execute(
        select(WebhookEndpoint).where(
            WebhookEndpoint.id == endpoint_id,
            WebhookEndpoint.user_id == current_user.id,
        )
    )
    endpoint = res.scalar_one_or_none()
    if not endpoint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook endpoint not found")

    try:
        secret = decrypt_secret(endpoint.secret_encrypted)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to decrypt webhook secret") from exc

    delivery_id = uuid.uuid4()
    ping_payload = {
        "event": "ping",
        "message": "Webhook connectivity test from TempMail Platform",
        "timestamp": int(time.time()),
    }
    import json
    payload_json = json.dumps(ping_payload, separators=(",", ":"), sort_keys=True)
    sig_header, _ = sign_payload(secret, payload_json)

    headers = {
        "Content-Type": "application/json",
        "User-Agent": "TempMail-Webhooks/1.0",
        "X-TempMail-Signature": sig_header,
        "X-TempMail-Event": "ping",
        "X-TempMail-Delivery": str(delivery_id),
    }

    status_code = None
    error_msg = None
    success = False

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(endpoint.url, content=payload_json, headers=headers)
            status_code = resp.status_code
            if resp.is_success:
                success = True
            else:
                error_msg = f"HTTP {status_code}: {resp.text[:200]}"
    except Exception as exc:
        error_msg = str(exc)

    # Record event in log
    test_event = WebhookEvent(
        id=delivery_id,
        endpoint_id=endpoint.id,
        event_type="ping",
        payload=ping_payload,
        delivered=success,
        attempts=1,
        last_attempted_at=datetime.datetime.now(datetime.UTC),
    )
    db.add(test_event)
    await db.commit()

    return WebhookTestResponse(
        success=success,
        status_code=status_code,
        error=error_msg,
    )


@router.get(
    "/{endpoint_id}/events",
    response_model=list[WebhookEventSummary],
    summary="List recent events for endpoint",
)
async def list_webhook_events(
    endpoint_id: uuid.UUID,
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[WebhookEventSummary]:
    """Retrieve recent webhook delivery events and statuses for troubleshooting."""
    res = await db.execute(
        select(WebhookEndpoint).where(
            WebhookEndpoint.id == endpoint_id,
            WebhookEndpoint.user_id == current_user.id,
        )
    )
    endpoint = res.scalar_one_or_none()
    if not endpoint:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook endpoint not found")

    events_res = await db.execute(
        select(WebhookEvent)
        .where(WebhookEvent.endpoint_id == endpoint_id)
        .order_by(WebhookEvent.created_at.desc())
        .limit(min(limit, 50))
    )
    events = events_res.scalars().all()
    return [WebhookEventSummary.model_validate(e) for e in events]


@router.get(
    "/events",
    summary="List recent webhook delivery logs across all active endpoints for the account",
)
async def list_all_webhook_events(
    limit: int = 50,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    from billing.features import plan_has_feature

    if not current_user.plan or not plan_has_feature(current_user.plan, "webhooks"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Webhook delivery logs require Pro Developer.",
        )

    res = await db.execute(
        select(WebhookEvent, WebhookEndpoint.url)
        .join(WebhookEndpoint, WebhookEvent.endpoint_id == WebhookEndpoint.id)
        .where(WebhookEndpoint.user_id == current_user.id)
        .order_by(WebhookEvent.created_at.desc())
        .limit(min(limit, 100))
    )
    return [
        {
            "id": str(ev.id),
            "endpoint_id": str(ev.endpoint_id),
            "url": ep_url,
            "event_type": ev.event_type,
            "payload": ev.payload or {},
            "delivered": ev.delivered,
            "attempts": ev.attempts,
            "last_attempted_at": ev.last_attempted_at.isoformat() if ev.last_attempted_at else None,
            "created_at": ev.created_at.isoformat(),
        }
        for ev, ep_url in res.all()
    ]


@router.post(
    "/events/{event_id}/redeliver",
    summary="Redeliver a previously recorded webhook event",
)
async def redeliver_webhook_event(
    event_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    from billing.features import plan_has_feature

    if not current_user.plan or not plan_has_feature(current_user.plan, "webhooks"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Webhook redelivery requires Pro Developer.",
        )

    res = await db.execute(
        select(WebhookEvent, WebhookEndpoint)
        .join(WebhookEndpoint, WebhookEvent.endpoint_id == WebhookEndpoint.id)
        .where(WebhookEvent.id == event_id, WebhookEndpoint.user_id == current_user.id)
    )
    row = res.first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook event not found")
    orig_event, endpoint = row

    import json

    secret = decrypt_secret(endpoint.secret_encrypted)
    payload_dict = dict(orig_event.payload or {})
    payload_json = json.dumps(payload_dict, separators=(",", ":"), sort_keys=True)
    sig_header, _ = sign_payload(secret, payload_json)
    new_delivery_id = uuid.uuid4()
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "TempMail-Webhooks/1.0",
        "X-TempMail-Signature": sig_header,
        "X-TempMail-Event": orig_event.event_type,
        "X-TempMail-Delivery": str(new_delivery_id),
    }

    success = False
    status_code = None
    error_msg = None
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(endpoint.url, content=payload_json, headers=headers)
            status_code = resp.status_code
            success = resp.is_success
            if not success:
                error_msg = f"HTTP {status_code}"
    except Exception as exc:
        error_msg = str(exc)

    redelivery = WebhookEvent(
        id=new_delivery_id,
        endpoint_id=endpoint.id,
        event_type=orig_event.event_type,
        payload=payload_dict,
        delivered=success,
        attempts=orig_event.attempts + 1,
        last_attempted_at=datetime.datetime.now(datetime.UTC),
    )
    db.add(redelivery)
    await db.commit()
    return {
        "id": str(redelivery.id),
        "delivered": success,
        "status_code": status_code,
        "error": error_msg,
    }
