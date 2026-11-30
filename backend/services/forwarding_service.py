"""
Passive, tracker-free self-forwarding service for Personal, Plus Family, and Pro accounts.

Architecture & Receive-Only Compliance:
- Never opens raw outbound TCP sockets or uses legacy mail submission libraries.
- Only forwards stripped, sanitized copies strictly to the verified account owner's
  own primary email address (no arbitrary third-party recipients or manual compose).
- Uses an optional configured HTTPS webhook bridge (`forwarding_http_webhook_url`)
  or persists privacy-safe metadata delivery records (`UsageRecord`).
"""
from __future__ import annotations

import httpx
import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from billing.features import plan_has_feature
from config import get_settings
from models import Inbox, Message, UsageRecord, User

logger = structlog.get_logger(__name__)


async def dispatch_clean_forward(
    user: User,
    inbox: Inbox,
    message: Message,
    body_text: str | None,
    sanitized_html: str | None,
    db: AsyncSession,
) -> bool:
    """
    Evaluate account + inbox forwarding policy and dispatch a clean, pixel-free forward
    strictly to the authenticated owner's own verified primary email.
    """
    if not user.plan or not plan_has_feature(user.plan, "owner_self_forward"):
        return False

    if not user.forwarding_enabled or not inbox.forwarding_enabled or inbox.is_paused:
        return False

    if message.is_quarantined or message.is_spam:
        return False

    account_email = (user.email or "").lower().strip()
    if not account_email:
        return False

    # Enforce strict owner-only target so arbitrary external addresses are impossible.
    target = (user.forwarding_target_email or account_email).lower().strip()
    if target != account_email:
        logger.warning(
            "clean_forward_target_mismatch_blocked",
            user_id=str(user.id),
            inbox_id=str(inbox.id),
        )
        return False

    settings = get_settings()
    delivered_via = "audit_mirror"

    if settings.forwarding_http_webhook_url:
        payload = {
            "event": "clean_forward",
            "to": target,
            "alias": inbox.address,
            "from": message.from_address,
            "subject": message.subject,
            "otp_code": message.otp_code,
            "tracking_pixels_stripped": int(message.tracking_pixels_stripped or 0),
            "body_text": body_text or "",
            "body_html": sanitized_html or "",
        }
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(settings.forwarding_http_webhook_url, json=payload)
                if 200 <= resp.status_code < 300:
                    delivered_via = "https_bridge"
                else:
                    logger.warning(
                        "clean_forward_bridge_non_2xx",
                        status_code=resp.status_code,
                        inbox_id=str(inbox.id),
                    )
        except Exception as exc:
            logger.warning("clean_forward_bridge_failed", error=str(exc), inbox_id=str(inbox.id))

    db.add(
        UsageRecord(
            user_id=user.id,
            event_type="clean_forward",
            quantity=1,
            event_metadata={
                "inbox_id": str(inbox.id),
                "message_id": str(message.id),
                "via": delivered_via,
                "pixels_stripped": int(message.tracking_pixels_stripped or 0),
                "otp_detected": bool(message.otp_detected),
            },
            region=inbox.region,
        )
    )
    await db.commit()
    return True
