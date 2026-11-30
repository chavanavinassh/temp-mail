"""
User endpoints: profile, private inboxes, plan usage, and settings.

Enforces:
- Plan quotas (max_inboxes limit).
- Cross-user isolation (users can only access their own resources).
- Never exposes internal secrets or outbound email options.
"""
from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime, timedelta

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.security import get_current_user
from billing.features import plan_has_feature
from config import get_settings
from database import get_db
from models import (
    Attachment,
    AuditLog,
    Domain,
    FamilyFolder,
    Inbox,
    Message,
    SmsOtpEntry,
    TeamMember,
    User,
)
from routers.inboxes import _generate_inbox_address, _hash_token
from services.audit_service import (
    get_user_accessible_org_ids,
    record_audit_event,
    require_min_role,
    resolve_inbox_actor_role,
)
from services.privacy_shield_service import (
    RESERVED_SUBDOMAINS,
    SUBDOMAIN_REGEX,
    get_clean_pool_domains,
    get_domains_for_plan,
)
from workers.domain_health_worker import check_disposable_risk
from schemas import (
    CleanDomainOption,
    CustomerAuditLogItem,
    CustomerAuditLogResponse,
    EmailIntelligenceResponse,
    InboxResponse,
    OtpFeedItem,
    OtpFeedResponse,
    PrivacyShieldResponse,
    PrivacyShieldUpdate,
    TeamMemberInvite,
    TeamMemberResponse,
    TopSenderStat,
    UserInboxClaimRequest,
    UserInboxControlsUpdate,
    UserInboxCreate,
    UserPublic,
    UserSettingsUpdate,
    UserUsageResponse,
)

logger = structlog.get_logger(__name__)
router = APIRouter()
settings = get_settings()

RESERVED_ALIASES = {
    "abuse",
    "admin",
    "administrator",
    "hostmaster",
    "mailer-daemon",
    "no-reply",
    "noreply",
    "postmaster",
    "root",
    "security",
    "support",
}


# ---------------------------------------------------------------------------
# GET /api/v1/users/me
# ---------------------------------------------------------------------------


@router.get(
    "/users/me",
    response_model=UserPublic,
    summary="Get user profile",
)
async def get_user_profile(current_user: User = Depends(get_current_user)) -> UserPublic:
    return UserPublic(
        id=current_user.id,
        email=current_user.email,
        is_verified=current_user.is_verified,
        is_admin=current_user.is_admin,
        plan_type=current_user.plan.name if current_user.plan else "free",
        region=current_user.region,
        alias_subdomain=current_user.alias_subdomain,
        forwarding_enabled=bool(current_user.forwarding_enabled),
        forwarding_target_email=current_user.forwarding_target_email or current_user.email,
        created_at=current_user.created_at,
    )


# ---------------------------------------------------------------------------
# GET /api/v1/users/me/inboxes
# ---------------------------------------------------------------------------


@router.get(
    "/users/me/inboxes",
    response_model=list[InboxResponse],
    summary="List all private inboxes owned by user or accessible via Family/Team membership",
)
async def list_user_inboxes(
    folder_id: uuid.UUID | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[InboxResponse]:
    org_ids = await get_user_accessible_org_ids(current_user.id, db)
    query = select(Inbox).where(
        Inbox.user_id.in_(org_ids),
        Inbox.status == "active",
    )
    if folder_id is not None:
        query = query.where(Inbox.folder_id == folder_id)
    result = await db.execute(query.order_by(Inbox.created_at.desc()))
    inboxes = result.scalars().all()

    visible: list[InboxResponse] = []
    for ib in inboxes:
        if ib.user_id == current_user.id:
            visible.append(InboxResponse.model_validate(ib))
        else:
            role = await resolve_inbox_actor_role(ib, current_user, db)
            if role is not None:
                visible.append(InboxResponse.model_validate(ib))
    return visible


# ---------------------------------------------------------------------------
# POST /api/v1/users/me/inboxes
# ---------------------------------------------------------------------------


@router.post(
    "/users/me/inboxes",
    response_model=InboxResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new private reusable inbox",
)
async def create_user_inbox(
    body: UserInboxCreate | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InboxResponse:
    plan = current_user.plan
    max_inboxes = plan.max_inboxes if plan else 1
    retention_seconds = plan.retention_seconds if plan else settings.retention_free_seconds

    # Check current active count
    count_res = await db.execute(
        select(func.count()).where(
            Inbox.user_id == current_user.id,
            Inbox.status == "active",
        )
    )
    current_count = count_res.scalar() or 0

    if max_inboxes >= 0 and current_count >= max_inboxes:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Inbox limit reached ({max_inboxes}). Upgrade your plan to add more inboxes.",
        )

    raw_token = secrets.token_urlsafe(32)

    target_domain: str
    plan_name = plan.name if plan else "free"
    plan_domain_entries = await get_domains_for_plan(db, plan_name, plan, settings)
    allowed_plan_domains = [e["domain"] for e in plan_domain_entries]
    sub_base = (settings.inbox_domain or "").strip() or (allowed_plan_domains[0] if allowed_plan_domains else "")
    user_subdomain_dom = (
        f"{current_user.alias_subdomain}.{sub_base}"
        if current_user.alias_subdomain and sub_base
        else None
    )

    if body and body.use_subdomain:
        if not plan or not plan_has_feature(plan, "private_subdomain"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Private subdomains are not enabled on this plan.",
            )
        if not user_subdomain_dom:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Claim your personal subdomain handle first in Privacy Shield settings.",
            )
        target_domain = user_subdomain_dom
    elif body and body.domain:
        requested_dom = body.domain.lower().strip()
        if requested_dom in allowed_plan_domains:
            target_domain = requested_dom
        elif user_subdomain_dom and requested_dom == user_subdomain_dom:
            if not plan or not plan_has_feature(plan, "private_subdomain"):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Clean consumer pool domains & private subdomains are not enabled on this plan.",
                )
            target_domain = requested_dom
        elif requested_dom in [d.lower().strip() for d in settings.clean_pool_domains]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Clean consumer pool domains & private subdomains are not enabled on this plan.",
            )
        else:
            sys_check = await db.execute(
                select(Domain).where(
                    Domain.domain == requested_dom,
                    Domain.is_system_domain == True,  # noqa: E712
                )
            )
            if sys_check.scalar_one_or_none():
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Domain '{requested_dom}' is not enabled for your current plan.",
                )
            if not plan or not plan_has_feature(plan, "custom_domains"):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Custom domain inboxes require a Plus or Pro plan.",
                )
            dom_res = await db.execute(
                select(Domain).where(
                    Domain.domain == requested_dom,
                    Domain.owner_user_id == current_user.id,
                    Domain.is_verified == True,  # noqa: E712
                )
            )
            if not dom_res.scalar_one_or_none():
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Selected custom domain is not verified or not owned by your account.",
                )
            target_domain = requested_dom
    else:
        if not allowed_plan_domains:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="No disposable mail domain is assigned to your plan yet. Please add/assign a mail domain in Admin -> Domain Management.",
            )
        target_domain = allowed_plan_domains[0]

    if body and body.custom_alias:
        if not plan or not plan_has_feature(plan, "custom_alias"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Custom inbound aliases require a Personal+ plan (or admin feature override).",
            )
        alias = body.custom_alias.lower().strip()
        import re
        if not re.match(r"^[a-z0-9]([a-z0-9._-]{0,62}[a-z0-9])?$", alias):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid alias format. Use 1-64 alphanumeric characters, dots, underscores, or hyphens.",
            )
        if alias in RESERVED_ALIASES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"The alias '{alias}' is reserved by the system.",
            )
        address = f"{alias}@{target_domain}"
        existing_res = await db.execute(
            select(Inbox).where(Inbox.address == address, Inbox.status == "active")
        )
        if existing_res.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"The address '{address}' is already in use.",
            )
    else:
        address = _generate_inbox_address(target_domain)

    expires_at = datetime.now(UTC) + timedelta(seconds=retention_seconds)

    folder_id_val = body.folder_id if body else None
    is_shared_team_val = bool(body.is_shared_with_team) if body else False
    if (folder_id_val or is_shared_team_val) and (not plan or not plan_has_feature(plan, "shared_folders")):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Shared family/team folders are not enabled on this plan.",
        )

    inbox = Inbox(
        id=uuid.uuid4(),
        address=address,
        user_id=current_user.id,
        access_token_hash=_hash_token(raw_token),
        plan_type=plan.name if plan else "free",
        status="active",
        region=settings.region,
        expires_at=expires_at,
        custom_label=body.custom_label if body else None,
        folder_id=folder_id_val,
        is_shared_with_team=is_shared_team_val,
    )
    db.add(inbox)
    await db.flush()
    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="inbox.create",
        resource_type="inbox",
        resource_id=str(inbox.id),
        metadata={"address": inbox.address, "plan": inbox.plan_type},
    )
    await db.commit()
    await db.refresh(inbox)

    logger.info("user_inbox_created", user_id=str(current_user.id), inbox_id=str(inbox.id))
    resp = InboxResponse.model_validate(inbox)
    resp.access_token = raw_token
    return resp


# ---------------------------------------------------------------------------
# DELETE /api/v1/users/me/inboxes/{inbox_id}
# ---------------------------------------------------------------------------


@router.delete(
    "/users/me/inboxes/{inbox_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a private inbox owned by user",
)
async def delete_user_inbox(
    inbox_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    result = await db.execute(select(Inbox).where(Inbox.id == inbox_id))
    inbox = result.scalar_one_or_none()
    if not inbox:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inbox not found")

    role = await resolve_inbox_actor_role(inbox, current_user, db)
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inbox not found")
    require_min_role(role, "member", detail="Viewers cannot delete organization inboxes.")

    inbox.status = "deleted"
    inbox.expires_at = datetime.now(UTC)  # Triggers S3 cleanup
    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="inbox.delete",
        resource_type="inbox",
        resource_id=str(inbox_id),
    )
    await db.commit()

    logger.info("user_inbox_deleted", user_id=str(current_user.id), inbox_id=str(inbox_id))


# ---------------------------------------------------------------------------
# PATCH /api/v1/users/me/inboxes/{inbox_id}/controls (Kill-Switch & Forwarding)
# ---------------------------------------------------------------------------


@router.patch(
    "/users/me/inboxes/{inbox_id}/controls",
    response_model=InboxResponse,
    summary="Toggle inbox pause kill-switch, clean owner forwarding, or label",
)
async def update_user_inbox_controls(
    inbox_id: uuid.UUID,
    body: UserInboxControlsUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InboxResponse:
    res = await db.execute(
        select(Inbox).where(
            Inbox.id == inbox_id,
            Inbox.user_id == current_user.id,
            Inbox.status == "active",
        )
    )
    inbox = res.scalar_one_or_none()
    if not inbox:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inbox not found")

    plan = current_user.plan
    if body.forwarding_enabled is not None:
        if body.forwarding_enabled and (not plan or not plan_has_feature(plan, "owner_self_forward")):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Clean forwarding is not enabled on this plan.",
            )
        inbox.forwarding_enabled = body.forwarding_enabled

    if body.is_paused is not None:
        if body.is_paused and (not plan or not plan_has_feature(plan, "inbox_kill_switch")):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Inbox pause kill-switch is not enabled on this plan.",
            )
        inbox.is_paused = body.is_paused

    if body.custom_label is not None:
        inbox.custom_label = body.custom_label.strip() or None

    if body.folder_id is not None or body.is_shared_with_team is not None:
        if not plan or not plan_has_feature(plan, "shared_folders"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Shared family folders are not enabled on this plan.",
            )
        if body.folder_id is not None:
            inbox.folder_id = body.folder_id
            inbox.is_shared_with_team = True
        if body.is_shared_with_team is not None:
            inbox.is_shared_with_team = body.is_shared_with_team

    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="inbox.controls_update",
        resource_type="inbox",
        resource_id=str(inbox.id),
        metadata={"is_paused": inbox.is_paused, "forwarding_enabled": inbox.forwarding_enabled},
    )
    await db.commit()
    await db.refresh(inbox)
    logger.info(
        "user_inbox_controls_updated",
        user_id=str(current_user.id),
        inbox_id=str(inbox.id),
        is_paused=inbox.is_paused,
        forwarding_enabled=inbox.forwarding_enabled,
    )
    return InboxResponse.model_validate(inbox)


# ---------------------------------------------------------------------------
# POST /api/v1/users/me/inboxes/claim (Save Ephemeral Guest Inbox)
# ---------------------------------------------------------------------------


@router.post(
    "/users/me/inboxes/claim",
    response_model=InboxResponse,
    summary="Claim an active guest inbox into the authenticated account and extend retention",
)
async def claim_guest_inbox(
    body: UserInboxClaimRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> InboxResponse:
    plan = current_user.plan
    max_inboxes = plan.max_inboxes if plan else 1
    retention_seconds = plan.retention_seconds if plan else settings.retention_free_seconds

    count_res = await db.execute(
        select(func.count(Inbox.id)).where(
            Inbox.user_id == current_user.id,
            Inbox.status == "active",
        )
    )
    current_count = count_res.scalar() or 0
    if current_count >= max_inboxes:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Inbox limit reached ({max_inboxes}). Upgrade to save additional guest inboxes.",
        )

    res = await db.execute(
        select(Inbox).where(
            Inbox.id == body.inbox_id,
            Inbox.status.in_(["active", "grace_vault"]),
        )
    )
    inbox = res.scalar_one_or_none()
    if not inbox:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guest inbox not found or expired")

    if inbox.user_id is not None:
        if inbox.user_id == current_user.id:
            return InboxResponse.model_validate(inbox)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inbox already belongs to another account")

    if _hash_token(body.inbox_access_token) != inbox.access_token_hash:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid guest inbox access token")

    now = datetime.now(UTC)
    if inbox.status == "grace_vault":
        plan_name = (plan.name if plan else "free").lower()
        grace_exp = inbox.grace_expires_at
        if grace_exp is not None and grace_exp.tzinfo is None:
            grace_exp = grace_exp.replace(tzinfo=UTC)
        if not plan or not plan_has_feature(plan, "grace_vault_recovery"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Recovering an expired Grace Vault inbox is not enabled on this plan.",
            )
        if grace_exp is None or grace_exp <= now:
            raise HTTPException(status_code=status.HTTP_410_GONE, detail="24h Grace Vault window has expired")

    target_expiry = now + timedelta(seconds=retention_seconds)
    current_exp = inbox.expires_at
    if current_exp.tzinfo is None:
        current_exp = current_exp.replace(tzinfo=UTC)

    inbox.user_id = current_user.id
    inbox.status = "active"
    inbox.grace_expires_at = None
    inbox.plan_type = plan.name if plan else "free"
    inbox.expires_at = max(target_expiry, current_exp)
    # Rotate anonymous session hash so guest token cannot access private inbox afterward
    inbox.access_token_hash = _hash_token(secrets.token_urlsafe(32))
    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="inbox.claim",
        resource_type="inbox",
        resource_id=str(inbox.id),
    )
    await db.commit()
    await db.refresh(inbox)

    logger.info("guest_inbox_claimed", user_id=str(current_user.id), inbox_id=str(inbox.id))
    return InboxResponse.model_validate(inbox)


# ---------------------------------------------------------------------------
# GET / PATCH /api/v1/users/me/privacy-shield (Subdomain, Clean Pool & Forwarding)
# ---------------------------------------------------------------------------


async def _build_privacy_shield_response(user: User, db: AsyncSession) -> PrivacyShieldResponse:
    plan_name = user.plan.name if user.plan else "free"
    has_subdomain = plan_has_feature(user.plan, "private_subdomain")
    has_clean_pool = plan_has_feature(user.plan, "clean_domain_pool")
    has_forwarding = plan_has_feature(user.plan, "owner_self_forward")
    plan_domain_entries = await get_domains_for_plan(db, plan_name, user.plan, settings)

    options: list[CleanDomainOption] = []
    sub_base = (settings.inbox_domain or "").strip() or (
        plan_domain_entries[0]["domain"] if plan_domain_entries else ""
    )
    if user.alias_subdomain and has_subdomain and sub_base:
        sub_host = f"{user.alias_subdomain}.{sub_base}"
        options.append(
            CleanDomainOption(
                domain=sub_host,
                kind="personal_subdomain",
                label=f"@{sub_host} (Your Private Subdomain)",
            )
        )
    else:
        sub_host = None

    plan_display = user.plan.display_name if user.plan else "Free Plan"
    for entry in plan_domain_entries:
        dom = entry["domain"]
        kind = entry["kind"]
        bl_status = "listed" if check_disposable_risk(dom) else "clean"
        if kind == "default":
            label = f"@{dom} (Default)"
        elif kind == "clean_pool":
            label = f"@{dom} (Clean Consumer Pool)"
        else:
            label = f"@{dom} ({plan_display})"
        options.append(
            CleanDomainOption(
                domain=dom,
                kind=kind,
                label=label,
                blacklist_status=bl_status,
                health_status="healthy",
            )
        )

    if user.plan and plan_has_feature(user.plan, "custom_domains"):
        custom_res = await db.execute(
            select(Domain).where(
                Domain.owner_user_id == user.id,
                Domain.is_verified == True,  # noqa: E712
            )
        )
        for cd in custom_res.scalars().all():
            options.append(CleanDomainOption(domain=cd.domain, kind="custom", label=f"@{cd.domain} (Custom)"))

    paused_res = await db.execute(
        select(func.count(Inbox.id)).where(
            Inbox.user_id == user.id,
            Inbox.status == "active",
            Inbox.is_paused == True,  # noqa: E712
        )
    )
    fwd_res = await db.execute(
        select(func.count(Inbox.id)).where(
            Inbox.user_id == user.id,
            Inbox.status == "active",
            Inbox.forwarding_enabled == True,  # noqa: E712
        )
    )

    return PrivacyShieldResponse(
        plan_name=plan_name,
        alias_subdomain=user.alias_subdomain,
        subdomain_host=sub_host,
        subdomain_unlocked=has_subdomain,
        clean_pool_unlocked=has_clean_pool,
        forwarding_unlocked=has_forwarding,
        forwarding_enabled=bool(user.forwarding_enabled),
        forwarding_target_email=user.forwarding_target_email or user.email,
        available_domains=options,
        paused_inboxes_count=paused_res.scalar() or 0,
        forwarding_inboxes_count=fwd_res.scalar() or 0,
    )


@router.get(
    "/users/me/privacy-shield",
    response_model=PrivacyShieldResponse,
    summary="Get private subdomain, clean domain pool, and clean forwarding configuration",
)
async def get_privacy_shield(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PrivacyShieldResponse:
    return await _build_privacy_shield_response(current_user, db)


@router.patch(
    "/users/me/privacy-shield",
    response_model=PrivacyShieldResponse,
    summary="Claim personal subdomain handle or configure passive owner-only clean forwarding",
)
async def update_privacy_shield(
    body: PrivacyShieldUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PrivacyShieldResponse:
    if not current_user.plan or (
        not plan_has_feature(current_user.plan, "private_subdomain")
        and not plan_has_feature(current_user.plan, "owner_self_forward")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Private subdomains and clean forwarding are not enabled on this plan.",
        )

    if body.alias_subdomain is not None:
        handle = body.alias_subdomain.lower().strip()
        if not SUBDOMAIN_REGEX.match(handle):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Subdomain handle must be 3-32 lowercase letters, numbers, or hyphens.",
            )
        if handle in RESERVED_SUBDOMAINS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"The subdomain '{handle}' is reserved.",
            )
        conflict_res = await db.execute(
            select(User).where(User.alias_subdomain == handle, User.id != current_user.id)
        )
        if conflict_res.scalar_one_or_none():
            dom_label = settings.inbox_domain or "subdomain"
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"The subdomain '@{handle}.{dom_label}' is already claimed.",
            )
        current_user.alias_subdomain = handle

    if body.forwarding_target_email is not None:
        requested_target = str(body.forwarding_target_email).lower().strip()
        owner_email = (current_user.email or "").lower().strip()
        if requested_target != owner_email:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Receive-only protection restricts clean forwarding strictly to your own verified account email.",
            )
        current_user.forwarding_target_email = owner_email

    if body.forwarding_enabled is not None:
        if body.forwarding_enabled and not current_user.email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="An account email address is required for passive self-forwarding.",
            )
        current_user.forwarding_enabled = body.forwarding_enabled
        if body.forwarding_enabled and not current_user.forwarding_target_email:
            current_user.forwarding_target_email = current_user.email

    await db.commit()
    await db.refresh(current_user)
    return await _build_privacy_shield_response(current_user, db)


# ---------------------------------------------------------------------------
# GET /api/v1/users/me/usage
# ---------------------------------------------------------------------------


@router.get(
    "/users/me/usage",
    response_model=UserUsageResponse,
    summary="Get user plan usage metrics",
)
async def get_user_usage(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserUsageResponse:
    plan = current_user.plan

    # Inboxes count
    inbox_res = await db.execute(
        select(func.count()).where(
            Inbox.user_id == current_user.id,
            Inbox.status == "active",
        )
    )
    inbox_count = inbox_res.scalar() or 0

    # Total messages & storage
    msg_res = await db.execute(
        select(func.count(Message.id), func.coalesce(func.sum(Message.size_bytes), 0))
        .join(Inbox, Message.inbox_id == Inbox.id)
        .where(Inbox.user_id == current_user.id)
    )
    msg_row = msg_res.one()
    msg_count = msg_row[0] or 0
    storage_bytes = msg_row[1] or 0

    # Custom domains count
    dom_res = await db.execute(
        select(func.count(Domain.id)).where(Domain.owner_user_id == current_user.id)
    )
    dom_count = dom_res.scalar() or 0

    # Team members count
    team_res = await db.execute(
        select(func.count(TeamMember.id)).where(TeamMember.organization_user_id == current_user.id)
    )
    team_count = team_res.scalar() or 0
    team_seats_used = team_count + 1

    from billing.features import plan_wildcard_alias_cap, resolve_plan_features, resolve_plan_limits

    return UserUsageResponse(
        inbox_count=inbox_count,
        max_inboxes=plan.max_inboxes if plan else 1,
        message_count=msg_count,
        storage_bytes=storage_bytes,
        max_storage_bytes=getattr(plan, "max_storage_bytes", 1_073_741_824) if plan else 52_428_800,
        max_custom_domains=getattr(plan, "max_custom_domains", 0) if plan else 0,
        custom_domain_count=dom_count,
        max_team_seats=getattr(plan, "max_team_seats", 1) if plan else 1,
        team_seats_used=team_seats_used,
        api_rate_limit_per_min=getattr(plan, "api_rate_limit_per_min", 60) if plan else 0,
        audit_logs_retention_days=getattr(plan, "audit_logs_retention_days", 0) if plan else 0,
        secure_sharing_configurable=plan_has_feature(plan, "share_links_configurable") if plan else False,
        priority_support=bool(getattr(plan, "priority_support", False)) if plan else False,
        max_wildcard_aliases=plan_wildcard_alias_cap(plan),
        features=resolve_plan_features(plan),
        feature_limits=resolve_plan_limits(plan),
        api_request_count_7d=0,
        plan_name=plan.name if plan else "free",
        retention_seconds=plan.retention_seconds if plan else settings.retention_free_seconds,
    )


# ---------------------------------------------------------------------------
# PATCH /api/v1/users/me/settings
# ---------------------------------------------------------------------------


@router.patch(
    "/users/me/settings",
    response_model=UserPublic,
    summary="Update user settings",
)
async def update_user_settings(
    body: UserSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserPublic:
    if body.email and body.email.lower().strip() != current_user.email:
        existing = await db.execute(
            select(User).where(User.email == body.email.lower().strip())
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email is already in use by another account",
            )
        current_user.email = body.email.lower().strip()
        current_user.is_verified = False
        await db.commit()
        await db.refresh(current_user)

    return UserPublic(
        id=current_user.id,
        email=current_user.email,
        is_verified=current_user.is_verified,
        plan_type=current_user.plan.name if current_user.plan else "free",
        region=current_user.region,
        created_at=current_user.created_at,
    )


# ---------------------------------------------------------------------------
# GET /api/v1/users/otp-feed (Dedicated Smart OTP Center)
# ---------------------------------------------------------------------------


@router.get(
    "/users/otp-feed",
    response_model=OtpFeedResponse,
    summary="Feed of recent verification OTPs across all active inboxes (Personal / Plus / Pro)",
)
async def get_otp_feed(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OtpFeedResponse:
    plan = current_user.plan
    if not plan or not plan_has_feature(plan, "otp_center"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Dedicated Smart OTP Center is not enabled on this plan.",
        )

    # Query user's own active inboxes + active shared family/team organization inboxes
    org_res = await db.execute(
        select(TeamMember.organization_user_id).where(
            TeamMember.member_user_id == current_user.id,
            TeamMember.status == "active",
        )
    )
    owner_ids = list({current_user.id, *[row[0] for row in org_res.all()]})

    inbox_res = await db.execute(
        select(Inbox.id, Inbox.address).where(
            Inbox.user_id.in_(owner_ids),
            Inbox.status == "active",
        )
    )
    inbox_rows = inbox_res.all()
    inbox_map = {row.id: row.address for row in inbox_rows}

    items: list[OtpFeedItem] = []
    if inbox_map:
        msg_res = await db.execute(
            select(Message).where(
                Message.inbox_id.in_(list(inbox_map.keys())),
                (Message.otp_detected == True) | (Message.otp_code.isnot(None)),  # noqa: E712
                Message.is_quarantined == False,  # noqa: E712
            ).order_by(Message.received_at.desc()).limit(50)
        )
        for m in msg_res.scalars().all():
            items.append(
                OtpFeedItem(
                    id=m.id,
                    inbox_id=m.inbox_id,
                    inbox_address=inbox_map.get(m.inbox_id, ""),
                    otp_code=m.otp_code or "OTP DETECTED",
                    otp_service=m.otp_service,
                    otp_expiry_hint=m.otp_expiry_hint,
                    received_at=m.received_at,
                    subject=m.subject,
                    from_address=m.from_address,
                )
            )

    # Merge BYO SMS-Webhook OTP entries for plans with SMS bridge feature
    if plan_has_feature(plan, "sms_otp_bridge"):
        sms_res = await db.execute(
            select(SmsOtpEntry)
            .where(SmsOtpEntry.user_id.in_(owner_ids), SmsOtpEntry.otp_code.isnot(None))
            .order_by(SmsOtpEntry.received_at.desc())
            .limit(20)
        )
        for sms in sms_res.scalars().all():
            items.append(
                OtpFeedItem(
                    id=sms.id,
                    inbox_id=sms.bridge_id,
                    inbox_address="SMS Bridge",
                    otp_code=sms.otp_code or "",
                    otp_service=sms.otp_service or "SMS",
                    otp_expiry_hint="SMS Bridge",
                    received_at=sms.received_at,
                    subject=sms.body_preview,
                    from_address=sms.sender,
                )
            )

    items.sort(key=lambda it: it.received_at, reverse=True)
    return OtpFeedResponse(otps=items[:50])


# ---------------------------------------------------------------------------
# GET /api/v1/users/email-intelligence (Analytics Dashboard)
# ---------------------------------------------------------------------------


@router.get(
    "/users/email-intelligence",
    response_model=EmailIntelligenceResponse,
    summary="Email traffic, categorization, security & tracker analytics (Plus / Pro)",
)
async def get_email_intelligence(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EmailIntelligenceResponse:
    plan = current_user.plan
    if not plan or not plan_has_feature(plan, "email_intelligence"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email Intelligence Analytics is not enabled on this plan.",
        )

    owner_ids = await get_user_accessible_org_ids(current_user.id, db)
    inbox_res = await db.execute(
        select(Inbox.id).where(Inbox.user_id.in_(owner_ids))
    )
    inbox_ids = [row[0] for row in inbox_res.all()]
    if not inbox_ids:
        return EmailIntelligenceResponse(
            total_received=0,
            otp_ratio_percent=0.0,
            categories={"otp": 0, "promotional": 0, "social": 0, "transactional": 0},
            top_senders=[],
            tracking_pixels_blocked=0,
            quarantined_attachments=0,
            clean_attachments=0,
        )

    # Aggregate message metrics
    msg_res = await db.execute(
        select(
            Message.id,
            Message.category,
            Message.from_address,
            Message.tracking_pixels_stripped,
            Message.otp_detected,
        ).where(
            Message.inbox_id.in_(inbox_ids),
            Message.is_quarantined == False,  # noqa: E712
        )
    )
    rows = msg_res.all()
    total_count = len(rows)
    categories = {"otp": 0, "promotional": 0, "social": 0, "transactional": 0}
    sender_counts: dict[str, int] = {}
    pixels_blocked = 0
    otp_count = 0

    for r in rows:
        cat = r.category or "transactional"
        categories[cat] = categories.get(cat, 0) + 1
        if r.otp_detected:
            otp_count += 1
        pixels_blocked += r.tracking_pixels_stripped or 0

        addr = r.from_address or "unknown"
        sender_key = addr.split("@")[-1].lower() if "@" in addr else addr.lower()
        sender_counts[sender_key] = sender_counts.get(sender_key, 0) + 1

    otp_ratio = round((otp_count / total_count * 100), 1) if total_count > 0 else 0.0

    sorted_senders = sorted(sender_counts.items(), key=lambda x: x[1], reverse=True)[:5]
    top_senders = [
        TopSenderStat(
            sender=s[0],
            count=s[1],
            percentage=round((s[1] / total_count * 100), 1) if total_count > 0 else 0.0,
        )
        for s in sorted_senders
    ]

    # Query attachment statistics
    att_res = await db.execute(
        select(Attachment.scan_status, func.count()).join(Message).where(
            Message.inbox_id.in_(inbox_ids)
        ).group_by(Attachment.scan_status)
    )
    att_counts = {row[0]: row[1] for row in att_res.all()}

    return EmailIntelligenceResponse(
        total_received=total_count,
        otp_ratio_percent=otp_ratio,
        categories=categories,
        top_senders=top_senders,
        tracking_pixels_blocked=pixels_blocked,
        quarantined_attachments=att_counts.get("infected", 0),
        clean_attachments=att_counts.get("clean", 0),
    )


# ---------------------------------------------------------------------------
# GET /api/v1/users/me/audit-logs (Customer Audit Trail)
# ---------------------------------------------------------------------------


@router.get(
    "/users/me/audit-logs",
    response_model=CustomerAuditLogResponse,
    summary="Customer self-serve audit trail (Plus / Pro)",
)
async def get_customer_audit_logs(
    current_user: User = Depends(get_current_user),
    action: str | None = None,
    limit: int = 50,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
) -> CustomerAuditLogResponse:
    plan = current_user.plan
    retention_days = getattr(plan, "audit_logs_retention_days", 0) if plan else 0
    if not plan or not plan_has_feature(plan, "audit_logs_export"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Customer audit trail requires a Pro plan (or admin feature override).",
        )
    if retention_days <= 0:
        retention_days = 90

    cutoff = datetime.now(UTC) - timedelta(days=retention_days)
    query = select(AuditLog).where(
        AuditLog.actor_user_id == current_user.id,
        AuditLog.created_at >= cutoff,
    )
    if action:
        query = query.where(AuditLog.action == action)

    count_query = select(func.count(AuditLog.id)).where(
        AuditLog.actor_user_id == current_user.id,
        AuditLog.created_at >= cutoff,
    )
    if action:
        count_query = count_query.where(AuditLog.action == action)

    total_count = (await db.execute(count_query)).scalar() or 0
    result = await db.execute(query.order_by(AuditLog.created_at.desc()).limit(limit).offset(offset))
    logs = result.scalars().all()

    return CustomerAuditLogResponse(
        logs=[
            CustomerAuditLogItem(
                id=log.id,
                action=log.action,
                resource_type=log.resource_type,
                resource_id=log.resource_id,
                ip_address=log.ip_address,
                event_metadata=log.event_metadata or {},
                created_at=log.created_at,
            )
            for log in logs
        ],
        retention_days=retention_days,
        total_count=total_count,
    )


# ---------------------------------------------------------------------------
# Team Collaboration Endpoints (Plus / Pro)
# ---------------------------------------------------------------------------


@router.get(
    "/users/me/team",
    response_model=list[TeamMemberResponse],
    summary="List team collaborators",
)
async def list_team_members(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TeamMemberResponse]:
    plan = current_user.plan
    max_seats = getattr(plan, "max_team_seats", 1) if plan else 1
    if not plan or not plan_has_feature(plan, "team_collaboration"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Family & team sharing requires a Plus Family or Pro plan (unless enabled by admin).",
        )
    effective_max_seats = max_seats if max_seats != 1 else 5

    res = await db.execute(
        select(TeamMember)
        .where(TeamMember.organization_user_id == current_user.id)
        .order_by(TeamMember.created_at.desc())
    )
    return [TeamMemberResponse.model_validate(m) for m in res.scalars().all()]


@router.post(
    "/users/me/team/invite",
    response_model=TeamMemberResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Invite a team collaborator",
)
async def invite_team_member(
    body: TeamMemberInvite,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TeamMemberResponse:
    plan = current_user.plan
    max_seats = getattr(plan, "max_team_seats", 1) if plan else 1
    if not plan or not plan_has_feature(plan, "team_collaboration"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Family & team sharing requires a Plus Family or Pro plan (unless enabled by admin).",
        )

    if body.role != "member" and not plan_has_feature(plan, "org_rbac"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Role-based access control (admin/viewer roles) is not enabled on this plan.",
        )

    # Check seat quota (-1 = unlimited; 1+ includes owner seat + (max_seats - 1) invited members)
    if max_seats >= 0:
        count_res = await db.execute(
            select(func.count(TeamMember.id)).where(TeamMember.organization_user_id == current_user.id)
        )
        existing_members = count_res.scalar() or 0
        if existing_members + 1 >= max_seats:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Family & team seat limit ({max_seats} seats) reached for {plan.display_name}. Upgrade to Pro for unlimited seats.",
            )

    invite_email = body.email.lower().strip()
    if invite_email == (current_user.email or "").lower():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot invite yourself as a team member")

    # Check if already invited
    existing_res = await db.execute(
        select(TeamMember).where(
            TeamMember.organization_user_id == current_user.id,
            TeamMember.invite_email == invite_email,
        )
    )
    if existing_res.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This user is already invited to your team")

    # Check if user already exists
    user_res = await db.execute(select(User).where(User.email == invite_email))
    target_user = user_res.scalar_one_or_none()

    invite_token = secrets.token_urlsafe(24)
    member = TeamMember(
        id=uuid.uuid4(),
        organization_user_id=current_user.id,
        member_user_id=target_user.id if target_user else None,
        invite_email=invite_email,
        invite_token=invite_token,
        role=body.role,
        status="active" if target_user else "pending",
    )
    db.add(member)
    await db.flush()
    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="team.invite",
        resource_type="team_member",
        resource_id=str(member.id),
        metadata={"invite_email": invite_email, "role": body.role},
    )
    await db.commit()
    await db.refresh(member)
    return TeamMemberResponse.model_validate(member)


class TeamInviteAcceptRequest(BaseModel):
    invite_token: str = Field(..., min_length=8, max_length=128)


@router.post(
    "/users/me/team/accept-invite",
    response_model=TeamMemberResponse,
    summary="Accept a pending team or family seat invitation using its invite_token",
)
async def accept_team_invite(
    body: TeamInviteAcceptRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TeamMemberResponse:
    res = await db.execute(
        select(TeamMember).where(
            TeamMember.invite_token == body.invite_token.strip(),
            TeamMember.status == "pending",
        )
    )
    member = res.scalar_one_or_none()
    if not member:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invitation token is invalid or already accepted.",
        )

    user_email = (current_user.email or "").lower().strip()
    if user_email != member.invite_email.lower().strip():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invitation email does not match the signed-in account.",
        )

    member.member_user_id = current_user.id
    member.status = "active"
    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="team.accept",
        resource_type="team_member",
        resource_id=str(member.id),
        metadata={"organization_user_id": str(member.organization_user_id), "role": member.role},
    )
    await db.commit()
    await db.refresh(member)
    return TeamMemberResponse.model_validate(member)


@router.delete(
    "/users/me/team/{member_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a team collaborator",
)
async def remove_team_member(
    member_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    res = await db.execute(
        select(TeamMember).where(
            TeamMember.id == member_id,
            TeamMember.organization_user_id == current_user.id,
        )
    )
    member = res.scalar_one_or_none()
    if not member:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team member not found")

    await db.delete(member)
    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="team.remove",
        resource_type="team_member",
        resource_id=str(member_id),
    )
    await db.commit()


