"""
Internal router — ONLY accessible within the Docker network.
Nginx MUST deny /internal/* from public internet.

Used by Postfix recipient_validator to check inbox validity.
"""
from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import Inbox

logger = structlog.get_logger(__name__)
router = APIRouter()


@router.post("/validate-recipient", include_in_schema=False)
async def validate_recipient(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> JSONResponse:
    """
    Called by Postfix recipient validation script.
    Returns 200 {"valid": true} if inbox exists and is active.
    Returns 200 {"valid": false} otherwise — Postfix will reject the recipient.
    """
    body = await request.json()
    address: str = body.get("address", "").lower().strip()

    if not address:
        return JSONResponse({"valid": False, "reason": "empty_address"})

    from config import get_settings
    from models import Domain
    from services.privacy_shield_service import get_all_platform_base_domains, parse_subdomain_handle, resolve_recipient_target

    settings = get_settings()

    base_address = address
    if "@" in address:
        local_part, domain_part = address.split("@", 1)
        if "+" in local_part:
            clean_local = local_part.split("+", 1)[0]
            base_address = f"{clean_local}@{domain_part}"

        known_bases = await get_all_platform_base_domains(db, settings)
        is_known_domain = domain_part in known_bases or parse_subdomain_handle(domain_part, known_bases) is not None

        if not is_known_domain:
            dom_res = await db.execute(
                select(Domain).where(
                    Domain.domain == domain_part,
                    Domain.is_verified == True,  # noqa: E712
                    Domain.health_status != "disabled",
                )
            )
            if not dom_res.scalar_one_or_none():
                logger.info("smtp_recipient_domain_unverified", address=address, domain=domain_part)
                return JSONResponse({"valid": False, "reason": "unverified_custom_domain"})

    inbox, subdomain_owner, err_reason = await resolve_recipient_target(base_address, db, auto_create=False)
    if err_reason:
        logger.info("smtp_recipient_rejected", address=address, reason=err_reason)
        return JSONResponse({"valid": False, "reason": err_reason})

    valid = inbox is not None or subdomain_owner is not None
    if not valid:
        logger.info("smtp_recipient_rejected", address=address)
        return JSONResponse({"valid": False})

    payload: dict = {"valid": True}
    if subdomain_owner is not None:
        payload["subdomain_owner"] = str(subdomain_owner.id)
    return JSONResponse(payload)


@router.post("/deliver-email", include_in_schema=False)
async def deliver_inbound_email(request: Request) -> JSONResponse:
    """
    Called ONLY on internal Docker backend_net by Postfix pipe delivery script.
    Enqueues base64-encoded RFC 822 message into Celery worker queue.
    """
    body = await request.json()
    raw_b64: str = body.get("raw_b64", "")
    recipient: str = (body.get("recipient") or "").strip().lower()
    if not raw_b64 or not recipient:
        return JSONResponse({"queued": False, "reason": "missing_payload"}, status_code=400)

    from workers.email_processor import process_incoming_email

    process_incoming_email.delay(raw_b64, recipient)
    return JSONResponse({"queued": True, "recipient": recipient}, status_code=202)
