"""
One-way Family & Indie Team Chat Alert Bridges (Telegram / Discord / Slack).
Architecture: Strictly outbound HTTPS webhook notifications (no inbound bot replies, zero SMTP).
Supports `redact_sensitive` toggle to hide sender/subject details in shared channels.
"""
from __future__ import annotations

import uuid

import httpx
import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from billing.features import plan_has_feature
from models import ChatBridge, Inbox, Message, User
from security.encryption import decrypt_secret

logger = structlog.get_logger(__name__)


def build_chat_payload(
    provider: str,
    inbox_address: str,
    message: Message,
    *,
    redact_sensitive: bool,
) -> dict:
    """Format a safe alert payload for Telegram, Discord, or Slack webhooks."""
    if redact_sensitive:
        headline = f"Shield Alert ({inbox_address}): New verified message arrived."
        if message.otp_detected:
            headline = f"Shield Alert ({inbox_address}): OTP detected (redacted — view in Vault)."
    else:
        sender = message.from_address or "Unknown sender"
        subj = message.subject or "(no subject)"
        otp_note = f" | OTP: {message.otp_code}" if message.otp_code else ""
        headline = f"[{inbox_address}] From: {sender} | Subject: {subj}{otp_note}"

    prov = provider.lower()
    if prov == "discord":
        return {"content": headline}
    if prov == "slack":
        return {"text": headline}
    # Telegram / generic HTTP webhook
    return {"text": headline, "event": "message.received", "inbox_address": inbox_address}


async def dispatch_chat_bridges(
    owner: User | None,
    inbox: Inbox,
    message: Message,
    db: AsyncSession,
) -> int:
    """Dispatch active one-way chat bridge alerts for plans with chat_bridges enabled."""
    if not owner or not owner.plan or not plan_has_feature(owner.plan, "chat_bridges"):
        return 0
    if message.is_quarantined or message.is_spam or inbox.is_paused:
        return 0

    res = await db.execute(
        select(ChatBridge).where(
            ChatBridge.user_id == owner.id,
            ChatBridge.is_active == True,  # noqa: E712
        )
    )
    bridges = res.scalars().all()
    if not bridges:
        return 0

    sent = 0
    async with httpx.AsyncClient(timeout=4.0) as client:
        for bridge in bridges:
            if bridge.otp_only and not message.otp_detected:
                continue
            if bridge.folder_id and bridge.folder_id != inbox.folder_id:
                continue
            try:
                url = decrypt_secret(bridge.webhook_url_encrypted)
                payload = build_chat_payload(
                    bridge.provider,
                    inbox.address,
                    message,
                    redact_sensitive=bool(bridge.redact_sensitive),
                )
                resp = await client.post(url, json=payload)
                if 200 <= resp.status_code < 300:
                    sent += 1
            except Exception as exc:
                logger.warning("chat_bridge_dispatch_failed", bridge_id=str(bridge.id), error=str(exc))
    return sent
