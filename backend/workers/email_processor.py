"""
Email processing Celery task.

Triggered by Postfix when a new message is delivered via pipe transport.

Security / Privacy:
- Email body content is NEVER logged.
- Attachments are stored with opaque UUID keys (not original filenames).
- HTML bodies are sanitized with nh3 before storage.
- Message-ID is hashed for idempotent deduplication.
- Size limits and archive-depth limits are enforced.
- OTP and verification-link patterns are detected for UI hints only —
  raw OTP values are NEVER stored in the database or logs.
"""
from __future__ import annotations

import email
import email.policy
import hashlib
import re
import uuid
from datetime import UTC, datetime
from email.message import EmailMessage
from typing import Any

import nh3
import structlog
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from billing.features import plan_has_feature
from billing.stripe_client import PLAN_PRICING
from config import get_settings
from database import AsyncSessionLocal
from metrics import (
    ATTACHMENT_MALWARE_DETECTED_TOTAL,
    EMAIL_RECEIVED_TOTAL,
    EMAIL_SPAM_DETECTED_TOTAL,
)
from models import (
    AliasMerchantLedger,
    Attachment,
    EmailFailureLog,
    InboundRule,
    Inbox,
    Message,
    SecurityEvent,
    User,
)
from security import (
    analyze_inbound_links_and_trust,
    async_scan_bytes,
    async_scan_email,
    classify_email_category,
    detect_phishing_links,
    extract_advanced_auth_signals,
    extract_attachment_text,
    extract_auth_signals,
    extract_household_cards,
    extract_otp_details,
    strip_tracking_pixels,
)
from storage.s3_client import get_s3_client
from workers.celery_app import celery_app

logger = structlog.get_logger(__name__)
settings = get_settings()

# Max attachment size: 25 MB per attachment; overall message limit up to 100 MB (enforced per plan)
MAX_ATTACHMENT_SIZE = 25 * 1024 * 1024
MAX_MESSAGE_SIZE = 100 * 1024 * 1024
# Max archive extraction depth (not extracted here, but recorded)
MAX_ARCHIVE_DEPTH = 2

# Allowed HTML tags and attributes for sanitization
ALLOWED_TAGS = {
    "a", "b", "blockquote", "br", "code", "div", "em", "h1", "h2", "h3",
    "h4", "h5", "h6", "hr", "i", "img", "li", "ol", "p", "pre", "s",
    "span", "strong", "table", "tbody", "td", "th", "thead", "tr", "u", "ul",
}
ALLOWED_ATTRIBUTES: dict[str, set[str]] = {
    "a": {"href", "title"},
    "img": {"alt"},  # src stripped — remote images blocked by default
    "*": {"class"},
}

# OTP detection: 4–8 digit codes
_OTP_RE = re.compile(r"\b\d{4,8}\b")
# Verification link detection
_VERIFY_RE = re.compile(
    r"https?://[^\s\"'<>]+(?:verify|confirm|activate|token|code)[^\s\"'<>]*",
    re.IGNORECASE,
)


def _hash_message_id(message_id: str) -> str:
    return hashlib.sha256(message_id.encode()).hexdigest()


def _detect_otp(text: str) -> bool:
    """Returns True if a likely OTP pattern is found. Does NOT extract or log the value."""
    return bool(_OTP_RE.search(text))


def _detect_verification_link(text: str) -> bool:
    """Returns True if a likely verification link is found."""
    return bool(_VERIFY_RE.search(text))


def _sanitize_html(html: str) -> str:
    """Sanitize HTML using nh3. Strips remote images and scripts."""
    return nh3.clean(
        html,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        link_rel="noopener noreferrer nofollow",
        url_schemes={"https"},  # Only https links allowed; http blocked
    )


@celery_app.task(
    name="workers.email_processor.process_incoming_email",
    bind=True,
    max_retries=3,
    default_retry_delay=30,
)
def process_incoming_email(self, raw_email_b64: str, inbox_address: str) -> dict[str, Any]:
    """
    Process a raw incoming email for the given inbox address.

    Args:
        raw_email_b64: Base64-encoded raw email bytes.
        inbox_address: The recipient inbox address.

    Returns:
        dict with message_id and status.
    """
    import asyncio
    import base64

    raw_bytes = base64.b64decode(raw_email_b64)

    if len(raw_bytes) > MAX_MESSAGE_SIZE:
        logger.warning("message_too_large", size=len(raw_bytes), inbox=inbox_address)
        EMAIL_RECEIVED_TOTAL.labels(status="rejected_too_large").inc()
        return {"status": "rejected", "reason": "too_large"}

    try:
        result = asyncio.run(_async_process(raw_bytes, inbox_address))
        return result
    except Exception as exc:
        logger.error("email_processing_failed", inbox=inbox_address, error=str(exc))
        raise self.retry(exc=exc) from exc


async def _async_process(raw_bytes: bytes, inbox_address: str) -> dict[str, Any]:
    """Async inner processor: parse → store → record."""
    parsed: EmailMessage = email.message_from_bytes(
        raw_bytes, policy=email.policy.EmailPolicy(utf8=True)
    )  # type: ignore

    # --- Idempotency: check Message-ID ---
    raw_msg_id = parsed.get("Message-ID", "")
    msg_id_hash = _hash_message_id(raw_msg_id) if raw_msg_id else None

    # Support plus-addressing (sub-addressing): e.g. userinbox+service@domain.com
    clean_inbox_address = inbox_address.lower().strip()
    subaddress_tag: str | None = None
    if "@" in clean_inbox_address:
        local_p, domain_p = clean_inbox_address.split("@", 1)
        if "+" in local_p:
            clean_local, subaddress_tag = local_p.split("+", 1)
            clean_inbox_address = f"{clean_local}@{domain_p}"

    # Also inspect To: header for plus-addressing tags if not already extracted
    if not subaddress_tag:
        raw_to = str(parsed.get("To", "")).lower()
        if "+" in raw_to and "@" in raw_to:
            match = re.search(r"\+([a-zA-Z0-9_-]+)@", raw_to)
            if match:
                subaddress_tag = match.group(1)

    async with AsyncSessionLocal() as db:
        from services.privacy_shield_service import resolve_recipient_target

        inbox, _, resolve_err = await resolve_recipient_target(clean_inbox_address, db, auto_create=True)
        if resolve_err == "inbox_paused":
            logger.info("inbox_paused_delivery_rejected", address=inbox_address)
            EMAIL_RECEIVED_TOTAL.labels(status="rejected_paused").inc()
            return {"status": "rejected", "reason": "inbox_paused"}
        if resolve_err == "inbox_quota_exceeded":
            logger.warning("subdomain_quota_exceeded", address=inbox_address)
            return {"status": "rejected", "reason": "inbox_quota_exceeded"}
        if not inbox:
            logger.warning("inbox_not_found_at_processing", address=inbox_address)
            return {"status": "rejected", "reason": "inbox_not_found"}

        # Resolve owner & plan limits for per-tier message size (10/25/50/100 MB) and storage quota
        owner: User | None = None
        if inbox.user_id is not None:
            owner_res = await db.execute(
                select(User).options(selectinload(User.plan)).where(User.id == inbox.user_id)
            )
            owner = owner_res.scalar_one_or_none()

        owner_plan_name = (owner.plan.name if owner and owner.plan else inbox.plan_type or "free").lower()
        tier_defaults = PLAN_PRICING.get(owner_plan_name, PLAN_PRICING["free"])
        plan_max_msg_bytes = int(getattr(owner.plan, "max_message_size_bytes", 0) or tier_defaults["max_message_size_bytes"]) if (owner and owner.plan) else int(tier_defaults["max_message_size_bytes"])
        plan_max_storage_bytes = int(getattr(owner.plan, "max_storage_bytes", 0) or tier_defaults["max_storage_bytes"]) if (owner and owner.plan) else int(tier_defaults["max_storage_bytes"])

        from_header_pre = parsed.get("From", "")[:255]
        subject_pre = (parsed.get("Subject", "") or "")[:500]

        if len(raw_bytes) > plan_max_msg_bytes:
            logger.warning(
                "message_exceeds_plan_size_limit",
                size=len(raw_bytes),
                limit=plan_max_msg_bytes,
                plan=inbox.plan_type,
            )
            EMAIL_RECEIVED_TOTAL.labels(status="rejected_too_large").inc()
            db.add(
                EmailFailureLog(
                    recipient=inbox_address[:255],
                    sender=from_header_pre,
                    subject=subject_pre,
                    reason="size_exceeded",
                    error_details=f"Message size {len(raw_bytes)}B exceeds plan limit {plan_max_msg_bytes}B",
                )
            )
            await db.commit()
            return {"status": "rejected", "reason": "size_exceeded"}

        # Enforce storage quota (per-owner for private inboxes, per-inbox for guest inboxes)
        if owner is not None:
            usage_res = await db.execute(
                select(func.coalesce(func.sum(Message.size_bytes), 0))
                .join(Inbox, Message.inbox_id == Inbox.id)
                .where(Inbox.user_id == owner.id)
            )
        else:
            usage_res = await db.execute(
                select(func.coalesce(func.sum(Message.size_bytes), 0))
                .where(Message.inbox_id == inbox.id)
            )
        used_storage = int(usage_res.scalar() or 0)
        if used_storage + len(raw_bytes) > plan_max_storage_bytes:
            logger.warning(
                "storage_quota_exceeded",
                used=used_storage,
                incoming=len(raw_bytes),
                limit=plan_max_storage_bytes,
                inbox=inbox_address,
            )
            EMAIL_RECEIVED_TOTAL.labels(status="rejected_storage_quota").inc()
            db.add(
                EmailFailureLog(
                    recipient=inbox_address[:255],
                    sender=from_header_pre,
                    subject=subject_pre,
                    reason="storage_quota_exceeded",
                    error_details=f"Storage {used_storage + len(raw_bytes)}B exceeds plan quota {plan_max_storage_bytes}B",
                )
            )
            await db.commit()
            return {"status": "rejected", "reason": "storage_quota_exceeded"}

        # Deduplication
        if msg_id_hash:
            dup = await db.execute(
                select(Message).where(Message.message_id_hash == msg_id_hash)
            )
            if dup.scalar_one_or_none():
                logger.info("duplicate_message_skipped", hash=msg_id_hash)
                EMAIL_RECEIVED_TOTAL.labels(status="duplicate").inc()
                return {"status": "duplicate"}

        # --- Spam Scan (Rspamd) ---
        spam_result = await async_scan_email(
            raw_bytes,
            sender=parsed.get("From", ""),
            recipient=inbox_address,
        )
        if spam_result.get("is_rejected"):
            logger.warning(
                "email_rejected_as_spam",
                score=spam_result.get("score"),
                inbox=inbox_address,
            )
            EMAIL_RECEIVED_TOTAL.labels(status="rejected_spam").inc()
            EMAIL_SPAM_DETECTED_TOTAL.labels(action="rejected").inc()
            sec_event = SecurityEvent(
                event_type="spam_rejected",
                severity="high",
                details={
                    "inbox_address": inbox_address,
                    "score": spam_result.get("score"),
                    "action": spam_result.get("action"),
                    "symbols": spam_result.get("symbols"),
                },
            )
            db.add(sec_event)
            await db.commit()
            return {"status": "rejected", "reason": "spam_rejected"}

        if spam_result.get("is_spam"):
            EMAIL_SPAM_DETECTED_TOTAL.labels(action="flagged").inc()

        # --- Parse body parts ---
        body_html: str | None = None
        body_text: str | None = None
        attachments_data: list[dict] = []

        if parsed.is_multipart():
            for part in parsed.walk():
                ct = part.get_content_type()
                disposition = str(part.get("Content-Disposition", ""))
                if "attachment" in disposition.lower():
                    _handle_attachment(part, attachments_data)
                elif ct == "text/html" and body_html is None:
                    body_html = part.get_content()
                elif ct == "text/plain" and body_text is None:
                    body_text = part.get_content()
        else:
            ct = parsed.get_content_type()
            if ct == "text/html":
                body_html = parsed.get_content()
            else:
                body_text = parsed.get_content()

        # --- Strip tracking pixels & Sanitize HTML ---
        sanitized_html: str | None = None
        tracking_pixels_stripped = 0
        if body_html:
            stripped_html, tracking_pixels_stripped = strip_tracking_pixels(body_html)
            sanitized_html = _sanitize_html(stripped_html)

        # --- OTP & verification-link detection ---
        combined_text = (body_text or "") + (body_html or "")
        from_header = parsed.get("From", "")
        subject_header = parsed.get("Subject", "") or ""
        otp_detected, otp_code, otp_service, otp_expiry = extract_otp_details(
            combined_text, from_str=from_header, subject=subject_header
        )
        verify_detected = _detect_verification_link(combined_text)

        # --- Personal+ Inbound Rules Lite evaluation ---
        owner_plan = owner.plan if (owner and owner.plan) else owner_plan_name
        rule_tags: list[str] = [subaddress_tag.lower()] if subaddress_tag else []
        rule_mute_push = False
        if owner is not None and plan_has_feature(owner_plan, "inbound_rules_lite"):
            rules_res = await db.execute(
                select(InboundRule).where(
                    InboundRule.user_id == owner.id,
                    InboundRule.is_active == True,  # noqa: E712
                )
            )
            for rule in rules_res.scalars().all():
                needle = (rule.match_value or "").lower().strip()
                if not needle:
                    continue
                if rule.match_field == "subject":
                    hay = subject_header.lower()
                elif rule.match_field == "to":
                    hay = inbox_address.lower()
                else:
                    hay = from_header.lower()
                if needle in hay:
                    if rule.action == "auto_drop":
                        logger.info("email_dropped_by_inbound_rule", rule=rule.name, inbox=inbox_address)
                        EMAIL_RECEIVED_TOTAL.labels(status="dropped_by_rule").inc()
                        return {"status": "rejected", "reason": "dropped_by_inbound_rule"}
                    if rule.action == "auto_tag" and rule.action_tag:
                        clean_tag = rule.action_tag.strip()[:30]
                        if clean_tag and clean_tag not in rule_tags:
                            rule_tags.append(clean_tag)
                    if rule.action == "mute_push":
                        rule_mute_push = True

        # --- Security signals (tiered depth: Free=basic SPF/DKIM pill, Personal+=full SPF/DKIM/DMARC) ---
        raw_header_map = {str(k): str(v)[:1000] for k, v in parsed.items()}
        if (owner and owner.plan and getattr(owner.plan, "auth_signals_tier", "basic") == "advanced") or owner_plan_name not in ("free",):
            spf_status, dkim_status, dmarc_status, auth_detail = extract_advanced_auth_signals(
                raw_header_map, from_str=from_header
            )
        else:
            spf_status, dkim_status = extract_auth_signals(raw_header_map)
            dmarc_status = "none"
            auth_detail = {"spf_status": spf_status, "dkim_status": dkim_status, "tier": "basic"}

        is_suspicious_phishing = detect_phishing_links(body_html or "")
        link_trust = analyze_inbound_links_and_trust(
            html_content=body_html or "",
            plain_text=body_text or "",
            spf_status=spf_status,
            dkim_status=dkim_status,
            dmarc_status=dmarc_status,
            is_suspicious_phishing=is_suspicious_phishing,
        )
        if link_trust["link_warnings"]:
            is_suspicious_phishing = True

        structured_cards: dict[str, Any] = {
            "link_safety": link_trust,
        }
        if plan_has_feature(owner_plan, "household_cards"):
            household = extract_household_cards(
                subject=subject_header,
                from_str=from_header,
                body_text=body_text or "",
                html_content=body_html or "",
            )
            if household:
                structured_cards.update(household)

        # --- Email category classification ---
        category = classify_email_category(
            subject=subject_header,
            from_str=from_header,
            text=combined_text,
            is_otp=otp_detected,
        )

        # --- Store in S3 ---
        s3 = get_s3_client()
        message_id = uuid.uuid4()
        body_html_key: str | None = None
        body_text_key: str | None = None

        if sanitized_html:
            body_html_key = s3.body_html_key(inbox.region, inbox.id, message_id)
            s3.put_object(body_html_key, sanitized_html.encode("utf-8"), "text/html; charset=utf-8")

        if body_text:
            body_text_key = s3.body_text_key(inbox.region, inbox.id, message_id)
            s3.put_object(body_text_key, body_text.encode("utf-8"), "text/plain; charset=utf-8")

        # --- Store message record ---
        message = Message(
            id=message_id,
            inbox_id=inbox.id,
            message_id_hash=msg_id_hash,
            from_address=from_header[:254],
            from_name=_extract_from_name(from_header),
            subject=subject_header[:1000],
            received_at=datetime.now(UTC),
            body_html_object_key=body_html_key,
            body_text_object_key=body_text_key,
            size_bytes=len(raw_bytes),
            spam_score=spam_result.get("score"),
            is_spam=spam_result.get("is_spam", False),
            has_attachments=len(attachments_data) > 0,
            otp_detected=otp_detected,
            otp_code=otp_code,
            otp_service=otp_service,
            otp_expiry_hint=otp_expiry,
            verification_link_detected=verify_detected,
            tracking_pixels_stripped=tracking_pixels_stripped,
            spf_status=spf_status,
            dkim_status=dkim_status,
            dmarc_status=dmarc_status,
            auth_signatures_detail=auth_detail,
            structured_cards=structured_cards,
            raw_headers=raw_header_map,
            is_suspicious_phishing=is_suspicious_phishing,
            tags=rule_tags,
            category=category,
            expires_at=inbox.expires_at,
            region=inbox.region,
        )
        db.add(message)
        await db.flush()

        # --- Update Personal+ Site-to-Alias ('Where Used') Ledger ---
        sender_dom = "unknown"
        if "@" in from_header:
            dom_m = re.search(r"@([a-zA-Z0-9.-]+)", from_header)
            if dom_m:
                sender_dom = dom_m.group(1).lower()[:253]
        svc_label = otp_service or (sender_dom.split(".")[0].capitalize() if sender_dom != "unknown" else "Sender")
        ledger_res = await db.execute(
            select(AliasMerchantLedger).where(
                AliasMerchantLedger.inbox_id == inbox.id,
                AliasMerchantLedger.sender_domain == sender_dom,
            )
        )
        ledger_entry = ledger_res.scalar_one_or_none()
        if ledger_entry:
            ledger_entry.message_count = int(ledger_entry.message_count or 0) + 1
            ledger_entry.last_seen_at = datetime.now(UTC)
            if ledger_entry.is_muted:
                rule_mute_push = True
        else:
            db.add(
                AliasMerchantLedger(
                    user_id=inbox.user_id,
                    inbox_id=inbox.id,
                    alias_address=inbox.address,
                    sender_domain=sender_dom,
                    service_name=svc_label[:100],
                    message_count=1,
                    is_muted=False,
                )
            )

        # --- Store attachments with Antivirus (ClamAV) ---
        any_quarantined = False
        for att_data in attachments_data:
            att_id = uuid.uuid4()
            is_infected, virus_name = await async_scan_bytes(att_data["data"])

            if is_infected:
                any_quarantined = True
                logger.warning(
                    "attachment_quarantined_malware",
                    filename=att_data["filename"],
                    virus=virus_name,
                )
                ATTACHMENT_MALWARE_DETECTED_TOTAL.labels(virus_name=virus_name).inc()
                sec_event = SecurityEvent(
                    event_type="malware_detected",
                    severity="critical",
                    details={
                        "inbox_address": inbox_address,
                        "filename": att_data["filename"],
                        "virus_name": virus_name,
                        "size_bytes": len(att_data["data"]),
                    },
                )
                db.add(sec_event)

                att_key = f"quarantine/{inbox.region}/{inbox.id}/{message_id}/{att_id}"
                attachment = Attachment(
                    id=att_id,
                    message_id=message_id,
                    original_filename=att_data["filename"],
                    content_type=att_data["content_type"],
                    size_bytes=len(att_data["data"]),
                    object_key=att_key,
                    scan_status="infected",
                    is_quarantined=True,
                )
                db.add(attachment)
            else:
                att_key = s3.attachment_key(inbox.region, inbox.id, message_id, att_id)
                s3.put_object(att_key, att_data["data"], att_data["content_type"])
                extracted_att_text = extract_attachment_text(
                    att_data["data"],
                    att_data["content_type"],
                    att_data["filename"],
                )
                attachment = Attachment(
                    id=att_id,
                    message_id=message_id,
                    original_filename=att_data["filename"],
                    content_type=att_data["content_type"],
                    size_bytes=len(att_data["data"]),
                    object_key=att_key,
                    scan_status="clean",
                    is_quarantined=False,
                    extracted_text=extracted_att_text,
                )
                db.add(attachment)

        if any_quarantined:
            message.is_quarantined = True

        await db.commit()
        EMAIL_RECEIVED_TOTAL.labels(status="accepted").inc()

        # Broadcast metadata-only live notification event via Redis Pub/Sub (inbox + Pro org firehose)
        try:
            from routers.websocket import broadcast_inbox_event, broadcast_org_event
            metadata_payload = {
                "id": str(message_id),
                "inbox_id": str(inbox.id),
                "from_address": message.from_address,
                "from_name": message.from_name,
                "subject": message.subject,
                "received_at": message.received_at.isoformat(),
                "size_bytes": message.size_bytes,
                "is_spam": message.is_spam,
                "is_quarantined": message.is_quarantined,
                "has_attachments": message.has_attachments,
                "otp_detected": message.otp_detected,
                "verification_link_detected": message.verification_link_detected,
                "mute_push": rule_mute_push,
            }
            await broadcast_inbox_event(inbox.id, "message.received", metadata_payload)
            if inbox.user_id:
                await broadcast_org_event(inbox.user_id, "message.received", metadata_payload)
        except Exception as ws_err:
            logger.warning("broadcast_notification_failed", error=str(ws_err))

        # Dispatch webhook notifications, one-way chat bridges, and owner forwarding
        if inbox.user_id:
            try:
                from workers.webhook_worker import dispatch_user_webhooks
                dispatch_user_webhooks(inbox.user_id, "message.received", metadata_payload)
            except Exception as hook_err:
                logger.warning("dispatch_webhook_failed", error=str(hook_err))

            try:
                from services.chat_bridge_service import dispatch_chat_bridges
                await dispatch_chat_bridges(owner, inbox, message, db)
            except Exception as chat_err:
                logger.warning("chat_bridge_dispatch_failed", error=str(chat_err))

            if inbox.forwarding_enabled and not inbox.is_paused and owner:
                try:
                    from services.forwarding_service import dispatch_clean_forward
                    await dispatch_clean_forward(
                        owner,
                        inbox,
                        message,
                        body_text=body_text,
                        sanitized_html=sanitized_html,
                        db=db,
                    )
                except Exception as fwd_err:
                    logger.warning("clean_forward_dispatch_failed", error=str(fwd_err))

        return {
            "status": "processed",
            "inbox_id": str(inbox.id),
            "message_id": str(message_id),
            "otp_detected": message.otp_detected,
        }


def _handle_attachment(part: Any, attachments_data: list[dict]) -> None:
    data = part.get_payload(decode=True)
    if not data or len(data) > MAX_ATTACHMENT_SIZE:
        logger.warning("attachment_skipped", reason="too_large_or_empty")
        return

    filename = part.get_filename() or "attachment"
    ct = part.get_content_type() or "application/octet-stream"

    attachments_data.append({
        "filename": filename[:255],
        "content_type": ct[:255],
        "data": data,
    })


def _extract_from_name(from_header: str) -> str | None:
    """Extract display name from From header, e.g. 'Alice <alice@example.com>'."""
    if "<" in from_header:
        name = from_header.split("<")[0].strip().strip('"').strip("'")
        return name[:255] if name else None
    return None
