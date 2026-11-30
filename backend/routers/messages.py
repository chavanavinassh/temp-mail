"""
Messages router.

Security:
- Body content is fetched from S3 via pre-signed URL logic, never from DB.
- WebSocket events expose metadata only — no body, OTP values, or tokens.
- Quarantined messages are hidden from normal listing.
"""
from __future__ import annotations

import asyncio
import base64
import time
import uuid
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import format_datetime
from typing import Any

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from billing.features import plan_has_feature
from billing.stripe_client import plan_satisfies
from config import get_settings
from database import get_db
from models import Attachment, ExtractionSchema, Inbox, Message, User
from rate_limiter import limiter
from routers.inboxes import _authorize_inbox_with_db, _get_inbox_or_404
from schemas import (
    MessageDetail,
    MessageReadStatusRequest,
    MessageSummarizeResponse,
    MessageSummary,
    MessageTagRequest,
)
from security import (
    apply_json_schema_extractor,
    extract_attachment_text,
    generate_email_summary,
    match_body_regex,
    run_qa_audit,
)
from services.audit_service import record_audit_event
from storage.s3_client import get_s3_client

logger = structlog.get_logger(__name__)
router = APIRouter()
settings = get_settings()


def _project_fields(payload: dict[str, Any], fields: str | None) -> dict[str, Any]:
    """Selectively project comma-separated fields when ?fields= is requested (CI optimization)."""
    if not fields:
        return payload
    allowed = {f.strip() for f in fields.split(",") if f.strip()}
    if not allowed:
        return payload
    # Always preserve id for client keying unless excluded explicitly; keep exact requested keys
    return {k: v for k, v in payload.items() if k in allowed}


# ---------------------------------------------------------------------------
# GET /api/v1/inboxes/{id}/messages
# ---------------------------------------------------------------------------


@router.get(
    "/inboxes/{inbox_id}/messages",
    response_model=None,
    summary="List messages in inbox (metadata with search, tag_prefix, unread_only, since & ?fields= projection)",
)
@limiter.limit(settings.rate_limit_inbox_read)
async def list_messages(
    request: Request,
    inbox_id: uuid.UUID,
    search: str | None = None,
    sender: str | None = None,
    otp_only: bool = False,
    starred_only: bool = False,
    pinned_only: bool = False,
    unread_only: bool = False,
    tag_prefix: str | None = None,
    since: datetime | None = None,
    category: str | None = None,
    has_attachments: bool | None = None,
    fields: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> Any:
    inbox = await _get_inbox_or_404(inbox_id, db)
    await _authorize_inbox_with_db(inbox, request, db)

    query = select(Message).where(
        Message.inbox_id == inbox_id,
        Message.is_quarantined == False,  # noqa: E712
    )

    if search:
        search_term = f"%{search.strip()}%"
        query = query.where(
            (Message.subject.ilike(search_term)) | (Message.from_address.ilike(search_term))
        )
    if sender:
        query = query.where(Message.from_address.ilike(f"%{sender.strip()}%"))
    if otp_only:
        query = query.where((Message.otp_detected == True) | (Message.otp_code.isnot(None)))  # noqa: E712
    if starred_only:
        query = query.where(Message.is_starred == True)  # noqa: E712
    if pinned_only:
        query = query.where(Message.is_pinned == True)  # noqa: E712
    if unread_only:
        query = query.where(Message.is_read == False)  # noqa: E712
    if since is not None:
        since_utc = since.replace(tzinfo=UTC) if since.tzinfo is None else since.astimezone(UTC)
        query = query.where(Message.received_at >= since_utc)
    if category:
        query = query.where(Message.category == category)
    if has_attachments is not None:
        query = query.where(Message.has_attachments == has_attachments)

    result = await db.execute(query.order_by(Message.received_at.desc()).limit(100))
    messages = result.scalars().all()
    if tag_prefix:
        tp = tag_prefix.strip().lower()
        local_pref = inbox.address.split("@", 1)[0].lower()
        messages = [
            m
            for m in messages
            if local_pref.startswith(tp) or any(str(t).lower().startswith(tp) for t in (m.tags or []))
        ]

    summaries = [MessageSummary.model_validate(m) for m in messages]
    if fields:
        return [_project_fields(s.model_dump(mode="json"), fields) for s in summaries]
    return summaries


async def _load_message_detail(
    message: Message,
    inbox_address: str,
    db: AsyncSession,
    *,
    include_body: bool = True,
) -> MessageDetail:
    """Mark message as read and assemble MessageDetail with optional body content."""
    was_unread = not message.is_read
    if was_unread:
        message.is_read = True

    body_html: str | None = None
    body_text: str | None = None
    if include_body:
        s3 = get_s3_client()
        if message.body_html_object_key:
            try:
                body_html = await s3.get_object_text(message.body_html_object_key)
            except Exception:
                logger.warning("s3_body_fetch_failed", message_id=str(message.id), type="html")

        if message.body_text_object_key:
            try:
                body_text = await s3.get_object_text(message.body_text_object_key)
            except Exception:
                logger.warning("s3_body_fetch_failed", message_id=str(message.id), type="text")

    detail = MessageDetail.model_validate(message)
    detail.is_read = True
    detail.to_address = inbox_address
    detail.body_html = body_html
    detail.body_text = body_text

    if was_unread:
        await db.commit()
    return detail


def _matches_wait_filters(
    msg: Message,
    subject: str | None,
    sender: str | None,
    otp_only: bool,
    since_utc: datetime | None,
    *,
    unread_only: bool = False,
    has_attachments: bool | None = None,
    tag_prefix: str | None = None,
    inbox_address: str = "",
) -> bool:
    if subject and subject.strip().lower() not in (msg.subject or "").lower():
        return False
    if sender and sender.strip().lower() not in (msg.from_address or "").lower():
        return False
    if otp_only and not (msg.otp_detected or msg.otp_code):
        return False
    if unread_only and msg.is_read:
        return False
    if has_attachments is not None and bool(msg.has_attachments) != has_attachments:
        return False
    if tag_prefix:
        tp = tag_prefix.strip().lower()
        local_pref = inbox_address.split("@", 1)[0].lower()
        if not local_pref.startswith(tp) and not any(str(t).lower().startswith(tp) for t in (msg.tags or [])):
            return False
    if since_utc is not None:
        rec = msg.received_at
        if rec.tzinfo is None:
            rec = rec.replace(tzinfo=UTC)
        else:
            rec = rec.astimezone(UTC)
        if rec < since_utc:
            return False
    return True


# ---------------------------------------------------------------------------
# GET /api/v1/inboxes/{id}/messages/wait (Developer CI waitForEmail)
# ---------------------------------------------------------------------------


@router.get(
    "/inboxes/{inbox_id}/messages/wait",
    response_model=None,
    summary="Wait for a matching incoming email in CI / automated E2E tests (Pro Developer)",
)
@limiter.limit(settings.rate_limit_inbox_read)
async def wait_for_message(
    request: Request,
    inbox_id: uuid.UUID,
    timeout_seconds: float = Query(default=15.0, ge=0.5, le=30.0),
    subject: str | None = Query(default=None),
    sender: str | None = Query(default=None),
    otp_only: bool = Query(default=False),
    unread_only: bool = Query(default=False),
    has_attachments: bool | None = Query(default=None),
    tag_prefix: str | None = Query(default=None),
    fields: str | None = Query(default=None),
    since: datetime | None = Query(default=None),
    include_body: bool = Query(default=True),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """
    Playwright/Cypress/Pytest friendly long-poll endpoint.
    Supports `tag_prefix`, `unread_only`, `has_attachments`, `since`, and `?fields=` projection.
    Strictly gated to Pro Developer accounts (anonymous guest bypass closed).
    """
    inbox = await _get_inbox_or_404(inbox_id, db)
    owner = await _authorize_inbox_with_db(inbox, request, db)

    if inbox.user_id is None or not owner or not owner.plan or not plan_has_feature(owner.plan, "ci_wait_for_email"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CI waitForEmail automation is not enabled on this plan.",
        )

    since_utc: datetime | None = None
    if since is not None:
        since_utc = since.replace(tzinfo=UTC) if since.tzinfo is None else since.astimezone(UTC)

    # When `tag_prefix` is supplied on a Pro account, also match sibling wildcard subdomain inboxes
    candidate_inboxes: list[Inbox] = [inbox]
    if tag_prefix and owner is not None:
        siblings_res = await db.execute(
            select(Inbox).where(
                Inbox.user_id == owner.id,
                Inbox.status == "active",
                Inbox.address.ilike(f"{tag_prefix.strip().lower()}%@%"),
            )
        )
        for sib in siblings_res.scalars().all():
            if sib.id != inbox.id:
                candidate_inboxes.append(sib)
    inbox_addr_map = {ib.id: ib.address for ib in candidate_inboxes}

    deadline = time.monotonic() + timeout_seconds
    first_pass = True

    while True:
        if not first_pass:
            db.expire_all()
            current_inbox = await _get_inbox_or_404(inbox_id, db)
            if current_inbox.status in ("expired", "deleted", "grace_vault"):
                raise HTTPException(status_code=status.HTTP_410_GONE, detail="Inbox has expired")
        first_pass = False

        res = await db.execute(
            select(Message)
            .options(selectinload(Message.attachments))
            .where(
                Message.inbox_id.in_(list(inbox_addr_map.keys())),
                Message.is_quarantined == False,  # noqa: E712
            )
            .order_by(Message.received_at.desc())
            .limit(25)
        )
        for candidate in res.scalars().all():
            cand_addr = inbox_addr_map.get(candidate.inbox_id, inbox.address)
            if _matches_wait_filters(
                candidate,
                subject,
                sender,
                otp_only,
                since_utc,
                unread_only=unread_only,
                has_attachments=has_attachments,
                tag_prefix=tag_prefix,
                inbox_address=cand_addr,
            ):
                detail = await _load_message_detail(
                    candidate, cand_addr, db, include_body=include_body
                )
                if fields:
                    return JSONResponse(content=_project_fields(detail.model_dump(mode="json"), fields))
                return detail

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise HTTPException(
                status_code=status.HTTP_408_REQUEST_TIMEOUT,
                detail="Timed out waiting for matching email in inbox",
            )
        await asyncio.sleep(min(0.25, remaining))


# ---------------------------------------------------------------------------
# GET /api/v1/messages/{id}
# ---------------------------------------------------------------------------


@router.get(
    "/messages/{message_id}",
    response_model=MessageDetail,
    summary="Get message detail with sanitized body",
)
@limiter.limit(settings.rate_limit_message_read)
async def get_message(
    request: Request,
    message_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> MessageDetail:
    result = await db.execute(
        select(Message)
        .options(selectinload(Message.attachments))
        .where(Message.id == message_id)
    )
    message = result.scalar_one_or_none()
    if not message:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")

    # Authorize via parent inbox (supports inbox token, JWT, or X-API-Key)
    inbox = await _get_inbox_or_404(message.inbox_id, db)
    await _authorize_inbox_with_db(inbox, request, db)

    if message.is_quarantined:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Message is quarantined")

    return await _load_message_detail(message, inbox.address, db, include_body=True)


# ---------------------------------------------------------------------------
# GET /api/v1/messages/{id}/export
# ---------------------------------------------------------------------------


@router.get(
    "/messages/{message_id}/export",
    summary="Export message as standard RFC 822 (.eml) format",
)
@limiter.limit(settings.rate_limit_message_read)
async def export_message(
    request: Request,
    message_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Exports the message and non-quarantined attachments as a downloadable .eml file."""
    result = await db.execute(
        select(Message).where(Message.id == message_id)
    )
    message = result.scalar_one_or_none()
    if not message:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")

    inbox = await _get_inbox_or_404(message.inbox_id, db)
    await _authorize_inbox_with_db(inbox, request, db)

    if message.is_quarantined:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Quarantined message cannot be exported")

    s3 = get_s3_client()
    body_html: str | None = None
    body_text: str | None = None

    if message.body_html_object_key:
        try:
            body_html = await s3.get_object_text(message.body_html_object_key)
        except Exception:
            logger.warning("s3_body_fetch_failed", message_id=str(message_id), type="html")

    if message.body_text_object_key:
        try:
            body_text = await s3.get_object_text(message.body_text_object_key)
        except Exception:
            logger.warning("s3_body_fetch_failed", message_id=str(message_id), type="text")

    # Fetch attachments
    att_res = await db.execute(
        select(Attachment).where(
            Attachment.message_id == message_id,
            Attachment.is_quarantined == False,  # noqa: E712
        )
    )
    attachments = att_res.scalars().all()

    # Construct RFC 822 EmailMessage
    eml = EmailMessage()
    from_header = (
        f"{message.from_name} <{message.from_address}>"
        if message.from_name
        else (message.from_address or "unknown@sender.com")
    )
    eml["From"] = from_header
    eml["To"] = inbox.address
    eml["Subject"] = message.subject or "(no subject)"
    eml["Date"] = format_datetime(message.received_at)
    eml["Message-ID"] = f"<{message.id}@{settings.inbox_domain or 'localhost.invalid'}>"
    eml["X-Mailer"] = "TempMail-Platform/1.0"

    # Set content
    if body_text and body_html:
        eml.set_content(body_text)
        eml.add_alternative(body_html, subtype="html")
    elif body_html:
        eml.set_content(body_html, subtype="html")
    else:
        eml.set_content(body_text or "")

    # Add attachments
    for att in attachments:
        try:
            content_bytes = await s3.get_object_bytes(att.object_key)
            maintype, subtype = (att.content_type or "application/octet-stream").split("/", 1)
            eml.add_attachment(
                content_bytes,
                maintype=maintype,
                subtype=subtype,
                filename=att.original_filename or f"attachment_{att.id}",
            )
        except Exception as exc:
            logger.warning("attachment_export_failed", attachment_id=str(att.id), error=str(exc))

    raw_eml = eml.as_bytes()
    safe_sub = "".join(c for c in (message.subject or "message") if c.isalnum() or c in ("-", "_"))[:30]
    filename = f"{safe_sub}_{str(message.id)[:8]}.eml"

    return Response(
        content=raw_eml,
        media_type="message/rfc822",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(len(raw_eml)),
        },
    )


# ---------------------------------------------------------------------------
# PATCH /api/v1/messages/{id}/star (Star / Bookmark Important Message)
# ---------------------------------------------------------------------------


@router.patch(
    "/messages/{message_id}/star",
    summary="Toggle starred / important status of a message",
)
@limiter.limit(settings.rate_limit_message_read)
async def toggle_star_message(
    request: Request,
    message_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    result = await db.execute(select(Message).where(Message.id == message_id))
    message = result.scalar_one_or_none()
    if not message:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")

    inbox = await _get_inbox_or_404(message.inbox_id, db)
    await _authorize_inbox_with_db(inbox, request, db, min_role="member")

    message.is_starred = not message.is_starred
    await db.commit()
    await db.refresh(message)

    return {"id": str(message.id), "is_starred": message.is_starred}


# ---------------------------------------------------------------------------
# PATCH /api/v1/messages/{id}/pin (Personal+ Receipt Protection)
# ---------------------------------------------------------------------------


@router.patch(
    "/messages/{message_id}/pin",
    summary="Pin or unpin an important receipt/message to exempt it from automatic TTL purge (Personal+)",
)
@limiter.limit(settings.rate_limit_message_read)
async def toggle_pin_message(
    request: Request,
    message_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    result = await db.execute(select(Message).where(Message.id == message_id))
    message = result.scalar_one_or_none()
    if not message:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")

    inbox = await _get_inbox_or_404(message.inbox_id, db)
    owner = await _authorize_inbox_with_db(inbox, request, db, min_role="member")
    if inbox.user_id is None or not owner or not owner.plan or not plan_has_feature(owner.plan, "pinned_receipts"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Receipt & message pinning is not enabled on this plan.",
        )

    message.is_pinned = not message.is_pinned
    await db.commit()
    await db.refresh(message)
    return {"id": str(message.id), "is_pinned": message.is_pinned}


# ---------------------------------------------------------------------------
# PATCH /api/v1/messages/{id}/read-status (Mark as Read / Unread)
# ---------------------------------------------------------------------------


@router.patch(
    "/messages/{message_id}/read-status",
    summary="Set read or unread status of a message",
)
@limiter.limit(settings.rate_limit_message_read)
async def toggle_read_status(
    request: Request,
    message_id: uuid.UUID,
    body: MessageReadStatusRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    result = await db.execute(select(Message).where(Message.id == message_id))
    message = result.scalar_one_or_none()
    if not message:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")

    inbox = await _get_inbox_or_404(message.inbox_id, db)
    await _authorize_inbox_with_db(inbox, request, db, min_role="member")

    message.is_read = body.is_read
    await db.commit()
    await db.refresh(message)

    return {"id": str(message.id), "is_read": message.is_read}


# ---------------------------------------------------------------------------
# PATCH /api/v1/messages/{id}/tags (Custom Message Labels / Tags)
# ---------------------------------------------------------------------------


@router.patch(
    "/messages/{message_id}/tags",
    summary="Apply custom organization tags to a message (Plus / Pro)",
)
@limiter.limit(settings.rate_limit_message_read)
async def set_message_tags(
    request: Request,
    message_id: uuid.UUID,
    body: MessageTagRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    result = await db.execute(select(Message).where(Message.id == message_id))
    message = result.scalar_one_or_none()
    if not message:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")

    inbox = await _get_inbox_or_404(message.inbox_id, db)
    owner = await _authorize_inbox_with_db(inbox, request, db, min_role="member")

    if inbox.user_id is None or not owner or not owner.plan or not plan_has_feature(owner.plan, "custom_tags"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Custom message tags are not enabled on this plan.",
        )

    # Sanitize and deduplicate tags
    cleaned_tags = list(dict.fromkeys(t.strip()[:30] for t in body.tags if t.strip()))[:10]
    message.tags = cleaned_tags
    await db.commit()
    await db.refresh(message)

    return {"id": str(message.id), "tags": message.tags}


# ---------------------------------------------------------------------------
# POST /api/v1/messages/{id}/summarize (AI Email Summarizer)
# ---------------------------------------------------------------------------


@router.post(
    "/messages/{message_id}/summarize",
    response_model=MessageSummarizeResponse,
    summary="Generate executive AI bullet-point summary (Plus / Pro)",
)
@limiter.limit(settings.rate_limit_message_read)
async def summarize_message(
    request: Request,
    message_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> MessageSummarizeResponse:
    result = await db.execute(select(Message).where(Message.id == message_id))
    message = result.scalar_one_or_none()
    if not message:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")

    inbox = await _get_inbox_or_404(message.inbox_id, db)
    owner = await _authorize_inbox_with_db(inbox, request, db, min_role="member")

    if inbox.user_id is None or not owner or not owner.plan or not plan_has_feature(owner.plan, "ai_summarizer"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="AI Email Summarizer is not enabled on this plan.",
        )

    if message.summary:
        return MessageSummarizeResponse(summary=message.summary)

    # Fetch text from S3
    s3 = get_s3_client()
    text_content = ""
    if message.body_text_object_key:
        try:
            text_content = await s3.get_object_text(message.body_text_object_key)
        except Exception as exc:
            logger.debug("s3_text_body_fetch_failed", message_id=str(message_id), error=str(exc))

    summary = generate_email_summary(text_content or message.subject or "", subject=message.subject or "")
    message.summary = summary
    await db.commit()
    return MessageSummarizeResponse(summary=summary)


# ---------------------------------------------------------------------------
# DELETE /api/v1/messages/{id}
# ---------------------------------------------------------------------------


@router.delete(
    "/messages/{message_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a single message and its attachments",
)
@limiter.limit(settings.rate_limit_message_read)
async def delete_message(
    request: Request,
    message_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Permanently deletes a message and purges its stored text, HTML, and attachments."""
    result = await db.execute(select(Message).where(Message.id == message_id))
    message = result.scalar_one_or_none()
    if not message:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")

    inbox = await _get_inbox_or_404(message.inbox_id, db)
    owner = await _authorize_inbox_with_db(inbox, request, db, min_role="member")

    s3 = get_s3_client()
    if message.body_html_object_key:
        s3.delete_object(message.body_html_object_key)
    if message.body_text_object_key:
        s3.delete_object(message.body_text_object_key)

    att_res = await db.execute(select(Attachment).where(Attachment.message_id == message_id))
    for att in att_res.scalars().all():
        if att.object_key:
            s3.delete_object(att.object_key)
        await db.delete(att)

    await db.delete(message)
    if owner:
        await record_audit_event(
            db,
            actor_user_id=owner.id,
            action="message.delete",
            resource_type="message",
            resource_id=str(message_id),
            request=request,
        )
    await db.commit()
    logger.info("message_deleted", message_id=str(message_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Sandboxed In-Browser PDF & Image Preview (Personal+) + Attachment Text (Plus+)
# ---------------------------------------------------------------------------


@router.get(
    "/attachments/{attachment_id}/preview",
    summary="Sandboxed inline preview for safe PDFs and images (Personal+)",
)
@limiter.limit(settings.rate_limit_message_read)
async def preview_attachment(
    request: Request,
    attachment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> Response:
    att = await db.get(Attachment, attachment_id)
    if not att:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found")

    message = await db.get(Message, att.message_id)
    if not message:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent message not found")

    inbox = await _get_inbox_or_404(message.inbox_id, db)
    owner = await _authorize_inbox_with_db(inbox, request, db)
    if inbox.user_id is None or not owner or not owner.plan or not plan_has_feature(owner.plan, "sandboxed_preview"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sandboxed attachment preview is not enabled on this plan.",
        )

    if att.is_quarantined or att.scan_status == "infected":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Infected attachment is quarantined")

    ct = (att.content_type or "application/octet-stream").lower()
    allowed_preview = ct.startswith("image/") or ct in ("application/pdf", "text/plain")
    if not allowed_preview:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only PDF, image, and plain-text attachments can be safely previewed in-browser.",
        )

    s3 = get_s3_client()
    raw_bytes = await s3.get_object_bytes(att.object_key)
    safe_name = "".join(c for c in (att.original_filename or "preview") if c.isalnum() or c in ("-", "_", "."))[:80]
    return Response(
        content=raw_bytes,
        media_type=ct,
        headers={
            "Content-Disposition": f'inline; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none'; img-src 'self' blob: data:; style-src 'unsafe-inline';",
        },
    )


@router.post(
    "/attachments/{attachment_id}/text",
    summary="Extract or retrieve searchable text from PDF/text attachment (Plus / Pro)",
)
@limiter.limit(settings.rate_limit_message_read)
async def extract_attachment_text_endpoint(
    request: Request,
    attachment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    att = await db.get(Attachment, attachment_id)
    if not att:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attachment not found")

    message = await db.get(Message, att.message_id)
    if not message:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent message not found")

    inbox = await _get_inbox_or_404(message.inbox_id, db)
    owner = await _authorize_inbox_with_db(inbox, request, db)
    if inbox.user_id is None or not owner or not owner.plan or not plan_has_feature(owner.plan, "attachment_text_index"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Attachment text extraction is not enabled on this plan.",
        )

    if att.is_quarantined or att.scan_status == "infected":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Infected attachment is quarantined")

    if att.extracted_text is None and att.object_key:
        try:
            raw_bytes = await get_s3_client().get_object_bytes(att.object_key)
            att.extracted_text = extract_attachment_text(raw_bytes, att.content_type, att.original_filename)
            await db.commit()
        except Exception as exc:
            logger.warning("attachment_text_extraction_failed", attachment_id=str(attachment_id), error=str(exc))

    return {
        "attachment_id": str(att.id),
        "filename": att.original_filename,
        "content_type": att.content_type,
        "extracted_text": att.extracted_text or "",
    }


# ---------------------------------------------------------------------------
# Pro Developer CI/CD: Inject, Regex Match, Schema Extract & Inbound QA Audit
# ---------------------------------------------------------------------------


class SyntheticInjectRequest(BaseModel):
    sender: str = Field(default="ci-runner@example.com", max_length=254)
    recipient_address: str | None = Field(default=None, max_length=254)
    subject: str = Field(default="CI Verification Token", max_length=500)
    body_text: str | None = Field(default=None, max_length=1_000_000)
    body_html: str | None = Field(default=None, max_length=1_000_000)
    raw_eml_b64: str | None = None


class RegexMatchRequest(BaseModel):
    pattern: str = Field(..., min_length=1, max_length=500)
    target: str = Field(default="all", pattern="^(all|subject|text|html)$")
    ignore_case: bool = True


class SchemaExtractRequest(BaseModel):
    schema_id: uuid.UUID | None = None
    fields_spec: dict[str, Any] | None = None


async def _load_message_text_pair(message: Message) -> tuple[str, str]:
    s3 = get_s3_client()
    body_html = ""
    body_text = ""
    if message.body_html_object_key:
        try:
            body_html = await s3.get_object_text(message.body_html_object_key)
        except Exception:
            pass
    if message.body_text_object_key:
        try:
            body_text = await s3.get_object_text(message.body_text_object_key)
        except Exception:
            pass
    return body_text, body_html


@router.post(
    "/inboxes/{inbox_id}/inject",
    status_code=status.HTTP_201_CREATED,
    summary="Synthetically inject a deterministic test email straight into the inbound pipeline (Pro Developer)",
)
async def inject_synthetic_message(
    request: Request,
    inbox_id: uuid.UUID,
    payload: SyntheticInjectRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Sub-second CI/E2E email injection directly into the receive-only processing pipeline."""
    from workers.email_processor import _async_process

    inbox = await _get_inbox_or_404(inbox_id, db)
    owner = await _authorize_inbox_with_db(inbox, request, db, min_role="member")
    if inbox.user_id is None or not owner or not owner.plan or not plan_has_feature(owner.plan, "synthetic_inject"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Synthetic inbound injection is not enabled on this plan.",
        )
    if inbox.is_paused:
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="Inbox is paused by its owner kill-switch.",
        )

    target_recipient = (payload.recipient_address or inbox.address).lower().strip()
    if payload.raw_eml_b64:
        raw_bytes = base64.b64decode(payload.raw_eml_b64)
    else:
        msg = EmailMessage()
        msg["From"] = payload.sender
        msg["To"] = target_recipient
        msg["Subject"] = payload.subject
        msg["Message-ID"] = f"<{uuid.uuid4()}@synthetic.local>"
        msg["Authentication-Results"] = "mx.tempmail; spf=pass; dkim=pass"
        msg.set_content(payload.body_text or "Synthetic CI message")
        if payload.body_html:
            msg.add_alternative(payload.body_html, subtype="html")
        raw_bytes = msg.as_bytes()

    result = await _async_process(raw_bytes, target_recipient)
    await record_audit_event(
        db,
        actor_user_id=owner.id,
        action="inbox.inject",
        resource_type="inbox",
        resource_id=str(inbox.id),
        request=request,
        metadata={"recipient": target_recipient},
    )
    await db.commit()
    return {
        "status": "injected",
        "inbox_id": str(inbox.id),
        "recipient": target_recipient,
        "processing_result": result,
    }


@router.post(
    "/messages/{message_id}/match",
    summary="Run server-side regex body matcher (decoding HTML entities like &#x3D;) (Pro Developer)",
)
async def match_message_regex(
    request: Request,
    message_id: uuid.UUID,
    body: RegexMatchRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    message = await db.get(Message, message_id)
    if not message:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    inbox = await _get_inbox_or_404(message.inbox_id, db)
    owner = await _authorize_inbox_with_db(inbox, request, db)
    if inbox.user_id is None or not owner or not owner.plan or not plan_has_feature(owner.plan, "regex_matcher"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Server-side regex matcher is not enabled on this plan.",
        )

    body_text, body_html = await _load_message_text_pair(message)
    try:
        return match_body_regex(
            pattern=body.pattern,
            subject=message.subject or "",
            body_text=body_text,
            body_html=body_html,
            target=body.target,
            flags_ignorecase=body.ignore_case,
        )
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid regex pattern: {exc}") from exc


@router.post(
    "/messages/{message_id}/extract",
    summary="Extract structured JSON fields using a saved or inline schema spec (Pro Developer)",
)
async def extract_message_schema(
    request: Request,
    message_id: uuid.UUID,
    body: SchemaExtractRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    message = await db.get(Message, message_id)
    if not message:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    inbox = await _get_inbox_or_404(message.inbox_id, db)
    owner = await _authorize_inbox_with_db(inbox, request, db)
    if inbox.user_id is None or not owner or not owner.plan or not plan_has_feature(owner.plan, "json_extractors"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="JSON Schema extractors are not enabled on this plan.",
        )

    fields_spec = body.fields_spec or {}
    if body.schema_id:
        schema_obj = await db.get(ExtractionSchema, body.schema_id)
        if not schema_obj or schema_obj.user_id != owner.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Extraction schema not found")
        fields_spec = schema_obj.fields_spec or {}

    if not fields_spec:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide schema_id or fields_spec")

    body_text, body_html = await _load_message_text_pair(message)
    return {
        "message_id": str(message.id),
        "extracted": apply_json_schema_extractor(
            fields_spec=fields_spec,
            subject=message.subject or "",
            body_text=body_text,
            body_html=body_html,
        ),
    }


@router.get(
    "/messages/{message_id}/qa-audit",
    summary="Run HTML/CSS compatibility, ADA/EAA accessibility, header & link audit (Pro Developer)",
)
async def qa_audit_message(
    request: Request,
    message_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    message = await db.get(Message, message_id)
    if not message:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    inbox = await _get_inbox_or_404(message.inbox_id, db)
    owner = await _authorize_inbox_with_db(inbox, request, db)
    if inbox.user_id is None or not owner or not owner.plan or not plan_has_feature(owner.plan, "qa_audit"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inbound QA Audit is not enabled on this plan.",
        )

    body_text, body_html = await _load_message_text_pair(message)
    return run_qa_audit(
        subject=message.subject or "",
        body_text=body_text,
        body_html=body_html,
        raw_headers=message.raw_headers or {},
        spam_score=message.spam_score,
        spf_status=message.spf_status or "none",
        dkim_status=message.dkim_status or "none",
        dmarc_status=message.dmarc_status or "none",
    )


