"""
Inbox router — public endpoints.

Security:
- POST /inboxes creates a temporary inbox; returns access_token ONCE.
- Access token is hashed and stored; raw token is never persisted.
- GET /inboxes/{id} requires the access_token in the Authorization header.
- No send/reply/forward operations exist.
"""
from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from database import get_db
from metrics import INBOX_CREATED_TOTAL
from models import Inbox, Message, Plan, User
from rate_limiter import limiter
from schemas import (
    CleanDomainOption,
    InboxCreate,
    InboxPairResponse,
    InboxResponse,
    InboxShareRequest,
    InboxShareTokenResponse,
    InboxStatus,
    MaskedAliasRequest,
    MaskedAliasResponse,
    MessageSummary,
)
from services.audit_service import record_audit_event, require_min_role, resolve_inbox_actor_role
from services.privacy_shield_service import generate_masked_alias, get_domains_for_plan

logger = structlog.get_logger(__name__)
router = APIRouter()
settings = get_settings()


def _generate_inbox_address(domain: str | None = None) -> str:
    """Generate a random, unpredictable inbox address on `domain` (or default `settings.inbox_domain`)."""
    random_part = secrets.token_urlsafe(8).lower().replace("-", "").replace("_", "")[:10]
    target_dom = (domain or settings.inbox_domain).lower().strip()
    return f"{random_part}@{target_dom}"


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _get_client_token(request: Request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:]
    return None


async def _get_inbox_or_404(inbox_id: uuid.UUID, db: AsyncSession) -> Inbox:
    result = await db.execute(select(Inbox).where(Inbox.id == inbox_id))
    inbox = result.scalar_one_or_none()
    if not inbox:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inbox not found")
    if inbox.status == "suspended":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This inbox has been suspended due to abuse reports",
        )
    if inbox.status == "grace_vault":
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Inbox expired — recoverable for 24h via Personal Grace Vault claim.",
        )
    if inbox.status in ("expired", "deleted"):
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Inbox has expired")
    return inbox


def _authorize_inbox(inbox: Inbox, request: Request) -> uuid.UUID | None:
    """
    Verify the request provides a valid token for this inbox.
    Returns decoded user UUID when authorized via user JWT, else None.
    """
    token = _get_client_token(request)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Access token required")

    token_hash = _hash_token(token)
    now = datetime.now(UTC)

    # Check active pairing/share token first (valid for both public and shared private inboxes)
    if inbox.share_token_hash and token_hash == inbox.share_token_hash:
        exp = inbox.share_token_expires_at
        if exp:
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=UTC)
            if exp > now:
                return None

    if inbox.user_id is None:
        # Public anonymous inbox: check SHA-256 hash
        if token_hash != inbox.access_token_hash:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid access token")
        return None

    # Private user inbox: decode JWT (membership checks are validated when DB is passed)
    from auth.security import decode_access_token
    payload = decode_access_token(token)
    sub = payload.get("sub")
    if not sub:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this private inbox")
    return uuid.UUID(sub)


async def _authorize_inbox_with_db(
    inbox: Inbox,
    request: Request,
    db: AsyncSession,
    *,
    min_role: str = "viewer",
) -> User | None:
    """
    Authorize inbox access across public inbox tokens, share tokens, user JWTs
    (including TeamMember RBAC), and Developer X-API-Key / Bearer tm_live_... credentials.
    Returns the acting User when authenticated via user JWT or API key.
    """
    api_key = request.headers.get("X-API-Key")
    token = _get_client_token(request)

    if api_key or (token and token.startswith("tm_live_")):
        from auth.api_key_auth import authenticate_api_key

        user = await authenticate_api_key((api_key or token or "").strip(), db)
        if inbox.user_id is not None:
            role = await resolve_inbox_actor_role(inbox, user, db)
            require_min_role(role, min_role, detail="Access denied to this private inbox (insufficient RBAC role)")
            return user
        # For anonymous public inboxes, still allow when valid public/share token was also supplied
        if token and not token.startswith("tm_live_"):
            _authorize_inbox(inbox, request)
            return user
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Public inbox requires its access_token in Authorization Bearer header",
        )

    actor_id = _authorize_inbox(inbox, request)
    if inbox.user_id is not None:
        from sqlalchemy.orm import selectinload

        # Allow pairing/share token bypass without JWT if already validated above
        if actor_id is None:
            res = await db.execute(
                select(User).options(selectinload(User.plan)).where(User.id == inbox.user_id)
            )
            return res.scalar_one_or_none()

        res = await db.execute(
            select(User).options(selectinload(User.plan)).where(User.id == actor_id)
        )
        actor = res.scalar_one_or_none()
        if not actor:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this private inbox")

        role = await resolve_inbox_actor_role(inbox, actor, db)
        require_min_role(role, min_role, detail="Access denied to this private inbox (insufficient RBAC role)")

        # Return inbox owner so tier checks govern inbox capabilities consistently
        if actor.id == inbox.user_id:
            return actor
        owner_res = await db.execute(
            select(User).options(selectinload(User.plan)).where(User.id == inbox.user_id)
        )
        return owner_res.scalar_one_or_none() or actor
    return None


@router.get(
    "/inboxes/domains",
    response_model=list[CleanDomainOption],
    summary="List active domains assigned to Free / Guest inboxes",
)
async def list_public_free_domains(
    db: AsyncSession = Depends(get_db),
) -> list[CleanDomainOption]:
    free_plan_res = await db.execute(select(Plan).where(Plan.name == "free"))
    free_plan = free_plan_res.scalar_one_or_none()
    entries = await get_domains_for_plan(db, "free", free_plan, settings)
    return [
        CleanDomainOption(
            domain=e["domain"],
            kind=e["kind"],
            label=f"@{e['domain']}" if idx > 0 else f"@{e['domain']} (Default)",
            blacklist_status="clean",
            health_status="healthy",
        )
        for idx, e in enumerate(entries)
    ]


# ---------------------------------------------------------------------------
# POST /api/v1/inboxes
# ---------------------------------------------------------------------------


@router.post(
    "/inboxes",
    response_model=InboxResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a temporary inbox",
)
@limiter.limit(settings.rate_limit_inbox_create)
async def create_inbox(
    request: Request,
    body: InboxCreate | None = None,
    db: AsyncSession = Depends(get_db),
) -> InboxResponse:
    """
    Generate a new disposable inbox.
    The access_token is returned ONCE here and is NOT stored in plaintext.
    """
    if settings.turnstile_secret_key:
        from security.captcha import verify_turnstile_token
        token = body.turnstile_token if body else None
        remote_ip = request.client.host if request.client else None
        valid = await verify_turnstile_token(token, remote_ip=remote_ip)
        if not valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="CAPTCHA verification failed",
            )

    from billing.features import plan_limit

    free_plan_res = await db.execute(select(Plan).where(Plan.name == "free"))
    free_plan = free_plan_res.scalar_one_or_none()
    free_ret_secs = (
        max(60, free_plan.retention_seconds)
        if free_plan and free_plan.retention_seconds
        else settings.retention_free_seconds
    )
    grace_hours = plan_limit(free_plan or "free", "grace_vault_hours")

    free_entries = await get_domains_for_plan(db, "free", free_plan, settings)
    free_allowed = [e["domain"] for e in free_entries]
    if not free_allowed:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No disposable mail domain is configured yet. An administrator must add a mail domain in Admin -> Domain Management.",
        )
    if body and body.domain:
        requested_dom = body.domain.lower().strip()
        if requested_dom not in free_allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Selected domain is not enabled for Free / Guest inboxes.",
            )
        target_domain = requested_dom
    else:
        target_domain = free_allowed[0]

    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_token(raw_token)
    address = _generate_inbox_address(target_domain)
    expires_at = datetime.now(UTC) + timedelta(seconds=free_ret_secs)
    grace_expires_at = expires_at + timedelta(hours=grace_hours) if grace_hours > 0 else None

    inbox = Inbox(
        address=address,
        access_token_hash=token_hash,
        plan_type="free",
        status="active",
        region=settings.region,
        expires_at=expires_at,
        grace_expires_at=grace_expires_at,
        custom_label=body.custom_label if body else None,
    )
    db.add(inbox)
    await db.commit()
    await db.refresh(inbox)

    INBOX_CREATED_TOTAL.labels(plan_type=inbox.plan_type, region=inbox.region).inc()
    logger.info("inbox_created", inbox_id=str(inbox.id), region=settings.region)

    response = InboxResponse.model_validate(inbox)
    response.access_token = raw_token  # Only time the raw token is exposed
    return response


# ---------------------------------------------------------------------------
# GET /api/v1/inboxes/{id}
# ---------------------------------------------------------------------------


@router.get(
    "/inboxes/{inbox_id}",
    response_model=InboxResponse,
    summary="Get inbox details",
)
@limiter.limit(settings.rate_limit_inbox_read)
async def get_inbox(
    request: Request,
    inbox_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> InboxResponse:
    inbox = await _get_inbox_or_404(inbox_id, db)
    await _authorize_inbox_with_db(inbox, request, db)
    return InboxResponse.model_validate(inbox)


# ---------------------------------------------------------------------------
# GET /api/v1/inboxes/{id}/status
# ---------------------------------------------------------------------------


@router.get(
    "/inboxes/{inbox_id}/status",
    response_model=InboxStatus,
    summary="Lightweight inbox status",
)
@limiter.limit(settings.rate_limit_inbox_read)
async def get_inbox_status(
    request: Request,
    inbox_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> InboxStatus:
    inbox = await _get_inbox_or_404(inbox_id, db)
    await _authorize_inbox_with_db(inbox, request, db)

    msg_count_result = await db.execute(
        select(func.count()).where(
            Message.inbox_id == inbox_id,
            Message.is_quarantined == False,  # noqa: E712
        )
    )
    unread_result = await db.execute(
        select(func.count()).where(
            Message.inbox_id == inbox_id,
            Message.is_read == False,  # noqa: E712
            Message.is_quarantined == False,  # noqa: E712
        )
    )

    return InboxStatus(
        id=inbox.id,
        address=inbox.address,
        status=inbox.status,
        expires_at=inbox.expires_at,
        message_count=msg_count_result.scalar() or 0,
        unread_count=unread_result.scalar() or 0,
    )


# ---------------------------------------------------------------------------
# DELETE /api/v1/inboxes/{id}
# ---------------------------------------------------------------------------


@router.delete(
    "/inboxes/{inbox_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete inbox and all its data",
)
@limiter.limit(settings.rate_limit_inbox_read)
async def delete_inbox(
    request: Request,
    inbox_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    inbox = await _get_inbox_or_404(inbox_id, db)
    owner = await _authorize_inbox_with_db(inbox, request, db, min_role="member")

    # S3 object deletion is handled by the expiry worker via cascade events.
    # Mark as deleted; expiry worker will clean storage objects.
    inbox.status = "deleted"
    inbox.expires_at = datetime.now(UTC)  # Trigger immediate cleanup
    if owner:
        await record_audit_event(
            db,
            actor_user_id=owner.id,
            action="inbox.delete",
            resource_type="inbox",
            resource_id=str(inbox.id),
            request=request,
        )
    await db.commit()

    logger.info("inbox_deleted", inbox_id=str(inbox_id))


# ---------------------------------------------------------------------------
# POST /api/v1/inboxes/{id}/extend (+10 Minutes / Reset Timer)
# ---------------------------------------------------------------------------


@router.post(
    "/inboxes/{inbox_id}/extend",
    response_model=InboxResponse,
    summary="Extend inbox expiry timer by 10 minutes",
)
@limiter.limit(settings.rate_limit_inbox_read)
async def extend_inbox(
    request: Request,
    inbox_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> InboxResponse:
    """
    Extends the inbox lifetime based on plan level:
    - Free: +10 minutes (max 1 hour from now)
    - Personal: +7 days (max 30 days from now)
    - Plus Family: +14 days (max 90 days from now)
    - Pro Developer: +14 days (max 90 days from now)
    """
    inbox = await _get_inbox_or_404(inbox_id, db)
    owner = await _authorize_inbox_with_db(inbox, request, db, min_role="member")

    now = datetime.now(UTC)
    current_expiry = inbox.expires_at
    if current_expiry.tzinfo is None:
        current_expiry = current_expiry.replace(tzinfo=UTC)

    base_time = max(now, current_expiry)

    from billing.features import plan_has_feature, plan_limit

    effective_plan: Plan | str = "free"
    if owner and owner.plan:
        effective_plan = owner.plan
    else:
        fp_res = await db.execute(select(Plan).where(Plan.name == "free"))
        effective_plan = fp_res.scalar_one_or_none() or "free"

    step_min = max(1, plan_limit(effective_plan, "extend_step_minutes"))
    max_min = max(1, plan_limit(effective_plan, "extend_max_minutes"))
    base_ret_secs = (
        getattr(effective_plan, "retention_seconds", settings.retention_free_seconds)
        if not isinstance(effective_plan, str)
        else settings.retention_free_seconds
    )
    new_expiry = base_time + timedelta(minutes=step_min)
    max_expiry = now + max(timedelta(minutes=max_min), timedelta(seconds=base_ret_secs))

    if new_expiry > max_expiry:
        new_expiry = max_expiry

    inbox.expires_at = new_expiry
    await db.commit()
    await db.refresh(inbox)

    logger.info("inbox_extended", inbox_id=str(inbox_id), new_expires_at=new_expiry.isoformat())
    return InboxResponse.model_validate(inbox)



# ---------------------------------------------------------------------------
# POST /api/v1/inboxes/{id}/pair-token (Instant Mobile QR Pairing)
# ---------------------------------------------------------------------------


@router.post(
    "/inboxes/{inbox_id}/pair-token",
    response_model=InboxShareTokenResponse,
    summary="Generate a short-lived QR pairing token for mobile access",
)
@limiter.limit(settings.rate_limit_inbox_create)
async def create_inbox_pair_token(
    request: Request,
    inbox_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> InboxShareTokenResponse:
    inbox = await _get_inbox_or_404(inbox_id, db)
    owner = await _authorize_inbox_with_db(inbox, request, db, min_role="member")

    from billing.features import plan_has_feature, plan_limit

    effective_plan: Plan | str = "free"
    if owner and owner.plan:
        effective_plan = owner.plan
    else:
        fp_res = await db.execute(select(Plan).where(Plan.name == "free"))
        effective_plan = fp_res.scalar_one_or_none() or "free"

    if not plan_has_feature(effective_plan, "qr_pairing"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Mobile QR pairing is not enabled on this plan.",
        )

    ttl_min = max(1, plan_limit(effective_plan, "qr_pair_ttl_minutes"))
    raw_token = f"pt_{secrets.token_urlsafe(32)}"
    expires_at = datetime.now(UTC) + timedelta(minutes=ttl_min)

    inbox.share_token_hash = _hash_token(raw_token)
    inbox.share_token_expires_at = expires_at
    await db.commit()

    return InboxShareTokenResponse(
        share_token=raw_token,
        share_url=f"/#pair={raw_token}",
        expires_at=expires_at,
        is_read_only=False,
    )


# ---------------------------------------------------------------------------
# GET /api/v1/inboxes/pair/{pair_token} (Resolve Mobile QR Pairing)
# ---------------------------------------------------------------------------


@router.get(
    "/inboxes/pair/{pair_token}",
    response_model=InboxPairResponse,
    summary="Exchange QR pairing token for session credentials",
)
@limiter.limit(settings.rate_limit_inbox_read)
async def resolve_inbox_pair_token(
    request: Request,
    pair_token: str,
    db: AsyncSession = Depends(get_db),
) -> InboxPairResponse:
    token_hash = _hash_token(pair_token)
    now = datetime.now(UTC)

    result = await db.execute(
        select(Inbox).where(
            Inbox.share_token_hash == token_hash,
            Inbox.share_token_expires_at > now,
            Inbox.status == "active",
        )
    )
    inbox = result.scalar_one_or_none()
    if not inbox:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pairing QR token is invalid or has expired.",
        )

    return InboxPairResponse(
        inbox_id=inbox.id,
        address=inbox.address,
        access_token=pair_token,
        plan_type=inbox.plan_type,
        expires_at=inbox.expires_at,
    )


@router.post(
    "/inboxes/{inbox_id}/masked-alias",
    response_model=MaskedAliasResponse,
    summary="Generate an unguessable opaque +mask sub-address mapped to this inbox (Free+)",
)
@limiter.limit(settings.rate_limit_inbox_create)
async def create_masked_alias(
    request: Request,
    inbox_id: uuid.UUID,
    body: MaskedAliasRequest | None = None,
    db: AsyncSession = Depends(get_db),
) -> MaskedAliasResponse:
    """
    Create an unpredictable `handle+m_<token>@domain` alias so third-party trackers
    cannot guess the underlying inbox address. 100% receive-only sub-address routing.
    """
    inbox = await _get_inbox_or_404(inbox_id, db)
    owner = await _authorize_inbox_with_db(inbox, request, db)
    from billing.features import plan_has_feature

    if not plan_has_feature(owner.plan if owner else "free", "masked_alias"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Opaque +mask aliases are disabled for this plan.",
        )
    masked_address, mask_tag = generate_masked_alias(inbox.address, body.hint if body else None)
    return MaskedAliasResponse(
        inbox_id=inbox.id,
        base_address=inbox.address,
        masked_address=masked_address,
        mask_tag=mask_tag,
    )


# ---------------------------------------------------------------------------
# POST /api/v1/inboxes/{id}/share-link (Read-Only Collaboration Link)
# ---------------------------------------------------------------------------


@router.post(
    "/inboxes/{inbox_id}/share-link",
    response_model=InboxShareTokenResponse,
    summary="Generate read-only share link for guest/team access (Plus / Pro)",
)
@limiter.limit(settings.rate_limit_inbox_create)
async def create_share_link(
    request: Request,
    inbox_id: uuid.UUID,
    body: InboxShareRequest | None = None,
    db: AsyncSession = Depends(get_db),
) -> InboxShareTokenResponse:
    inbox = await _get_inbox_or_404(inbox_id, db)
    owner = await _authorize_inbox_with_db(inbox, request, db, min_role="member")

    if inbox.user_id is None or not owner:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Secure inbox sharing requires a Plus Family or Pro plan. Save your guest inbox first.",
        )

    from billing.features import plan_has_feature, plan_limit

    if not plan_has_feature(owner.plan, "share_links"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Secure inbox sharing is not available on Free or Personal plans. Upgrade to Plus or Pro.",
        )

    max_share_days = plan_limit(owner.plan, "share_link_max_days")
    if plan_has_feature(owner.plan, "share_links_configurable"):
        cap_days = max(1, max_share_days if max_share_days > 0 else 90)
        if body and body.expires_in_days:
            days = max(1, min(cap_days, body.expires_in_days))
        else:
            days = min(30, cap_days)
    else:
        fixed_days = max(1, max_share_days if max_share_days > 0 else 7)
        if body and body.expires_in_days and body.expires_in_days > fixed_days:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Plus plan share links are fixed to {fixed_days} days max. Upgrade to Pro for configurable expiration up to 90 days.",
            )
        days = fixed_days

    raw_token = f"sh_{secrets.token_urlsafe(32)}"
    expires_at = datetime.now(UTC) + timedelta(days=days)
    raw_password = body.password.strip() if (body and body.password and body.password.strip()) else None

    inbox.share_token_hash = _hash_token(raw_token)
    inbox.share_token_expires_at = expires_at
    inbox.share_password_hash = _hash_token(raw_password) if raw_password else None

    await record_audit_event(
        db,
        actor_user_id=owner.id,
        action="share_link.create",
        resource_type="inbox",
        resource_id=str(inbox.id),
        request=request,
        metadata={"expires_in_days": days, "password_protected": bool(raw_password)},
    )
    await db.commit()

    return InboxShareTokenResponse(
        share_token=raw_token,
        share_url=f"/#shared={raw_token}",
        expires_at=expires_at,
        is_read_only=True,
        is_password_protected=bool(raw_password),
    )


# ---------------------------------------------------------------------------
# DELETE /api/v1/inboxes/{id}/share-link (Revoke Guest Link)
# ---------------------------------------------------------------------------


@router.delete(
    "/inboxes/{inbox_id}/share-link",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke active guest share link",
)
@limiter.limit(settings.rate_limit_inbox_create)
async def revoke_share_link(
    request: Request,
    inbox_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    inbox = await _get_inbox_or_404(inbox_id, db)
    await _authorize_inbox_with_db(inbox, request, db, min_role="member")

    inbox.share_token_hash = None
    inbox.share_token_expires_at = None
    inbox.share_password_hash = None
    await db.commit()


# ---------------------------------------------------------------------------
# GET /api/v1/shared-inboxes/{share_token} (Guest Read-Only View)
# ---------------------------------------------------------------------------


@router.get(
    "/shared-inboxes/{share_token}",
    summary="Public read-only guest access to shared inbox (supports PIN/passcode lock)",
)
@limiter.limit(settings.rate_limit_inbox_read)
async def get_shared_inbox(
    request: Request,
    share_token: str,
    password: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    token_hash = _hash_token(share_token)
    now = datetime.now(UTC)

    result = await db.execute(
        select(Inbox).where(
            Inbox.share_token_hash == token_hash,
            Inbox.share_token_expires_at > now,
            Inbox.status == "active",
        )
    )
    inbox = result.scalar_one_or_none()
    if not inbox:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Shared inbox link is invalid or has expired.",
        )

    if inbox.share_password_hash:
        supplied_pin = (request.headers.get("X-Share-Password") or password or "").strip()
        if not supplied_pin:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="PIN or passcode required to view this shared inbox.",
                headers={"X-Share-Pin-Required": "true"},
            )
        if _hash_token(supplied_pin) != inbox.share_password_hash:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid share link PIN or passcode.",
            )

    msg_res = await db.execute(
        select(Message).where(
            Message.inbox_id == inbox.id,
            Message.is_quarantined == False,  # noqa: E712
        ).order_by(Message.received_at.desc()).limit(100)
    )
    messages = msg_res.scalars().all()

    return {
        "inbox": {
            "id": str(inbox.id),
            "address": inbox.address,
            "status": inbox.status,
            "expires_at": inbox.expires_at.isoformat(),
            "custom_label": inbox.custom_label,
            "is_read_only": True,
        },
        "messages": [MessageSummary.model_validate(m).model_dump() for m in messages],
    }


# ---------------------------------------------------------------------------
# POST /api/v1/inboxes/{id}/simulate-email (Live Testing / Simulation)
# ---------------------------------------------------------------------------


class SimulateEmailRequest(InboxCreate):
    sender: str = "Google Security <no-reply@accounts.google.com>"
    recipient_address: str | None = None
    subject: str = "G-839201 is your Google verification code"
    body_text: str | None = "Your Google verification code is G-839201. It will expire in 10 minutes. Do not share this code."
    body_html: str | None = None


@router.post(
    "/inboxes/{inbox_id}/simulate-email",
    summary="Simulate receiving an inbound email for live testing and demonstrations",
)
async def simulate_incoming_email(
    inbox_id: uuid.UUID,
    payload: SimulateEmailRequest = SimulateEmailRequest(),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Delivers a realistic test email into the specified inbox."""
    from email.message import EmailMessage

    from workers.email_processor import _async_process

    inbox = await _get_inbox_or_404(inbox_id, db)
    if inbox.is_paused:
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail="This inbox is paused by its owner kill-switch. Resume delivery to receive messages.",
        )
    target_recipient = payload.recipient_address or inbox.address

    html_content = payload.body_html
    if not html_content:
        html_content = f"""<div style="font-family:sans-serif; padding:16px;">
            <h2 style="color:#1a73e8; margin-top:0;">{payload.subject}</h2>
            <p>{payload.body_text or 'Here is your verification code.'}</p>
            <div style="margin:20px 0; padding:12px; background:#f1f3f4; border-radius:8px; display:inline-block; font-size:24px; font-weight:bold; letter-spacing:2px; color:#202124;">
                G-839201
            </div>
            <p style="font-size:12px; color:#5f6368;">This email was sent to verify your email address. Do not share this code with anyone.</p>
            <img src="https://analytics.example.com/beacon/pixel.gif" width="1" height="1" style="display:none;" alt="tracking" />
        </div>"""

    msg = EmailMessage()
    msg["From"] = payload.sender
    msg["To"] = target_recipient
    msg["Subject"] = payload.subject
    msg["Message-ID"] = f"<{uuid.uuid4()}@mail.example.com>"
    msg["Authentication-Results"] = "mx.tempmail; spf=pass (google.com); dkim=pass (header.i=@accounts.google.com)"
    msg.set_content(payload.body_text or "Your verification code is G-839201.")
    msg.add_alternative(html_content, subtype="html")

    raw_bytes = msg.as_bytes()
    result = await _async_process(raw_bytes, target_recipient)

    return {
        "status": "delivered",
        "inbox_address": inbox.address,
        "recipient": target_recipient,
        "processing_result": result,
    }


