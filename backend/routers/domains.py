"""
Custom Domains router.

Allows users with custom_domain_access (Plus, Pro) to:
- Register their own domains for disposable receive-only inboxes.
- View required DNS configuration instructions (TXT challenge & MX routing).
- Trigger live DNS verification checks.
- Delete registered domains.

Security:
- Never permits relay or sending configuration.
- Rejects system domains.
"""
from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.security import get_current_user
from config import get_settings
from database import get_db
from models import Domain, RegionalRoute, User
from schemas import (
    CleanDomainOption,
    DomainCreate,
    DomainCreatedResponse,
    DomainResponse,
    DomainVerifyResponse,
)
from services.privacy_shield_service import get_clean_pool_domains
from services.audit_service import record_audit_event
from services.domain_service import (
    PLATFORM_MX_HOST,
    PLATFORM_MX_PRIORITY,
    build_dns_instructions,
    generate_domain_token,
    verify_domain_dns,
)
from workers.domain_health_worker import check_disposable_risk, evaluate_domain_health

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/domains", tags=["Custom Domains"])
settings = get_settings()

DOMAIN_REGEX = re.compile(
    r"^(?=.{1,253}$)(?!-)[A-Za-z0-9-]{1,63}(?<!-)(\.[A-Za-z0-9-]{1,63})+$"
)


@router.post(
    "",
    response_model=DomainCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a custom domain",
)
async def create_custom_domain(
    body: DomainCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DomainCreatedResponse:
    """
    Register a custom domain for inbound disposable mail.
    Returns the required DNS challenge TXT and MX records.
    """
    from billing.features import plan_has_feature

    if not current_user.plan or not plan_has_feature(current_user.plan, "custom_domains"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Custom domain access is not enabled on your plan. Upgrade to Plus Family or Pro.",
        )

    # Check custom domain quota: Plus Family = 2 max, Pro = unlimited (-1)
    max_domains = getattr(current_user.plan, "max_custom_domains", 0)
    if max_domains > 0:
        count_res = await db.execute(
            select(func.count(Domain.id)).where(Domain.owner_user_id == current_user.id)
        )
        current_domains_count = count_res.scalar() or 0
        if current_domains_count >= max_domains:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Custom domain limit reached ({max_domains} domains max for {current_user.plan.display_name}). Upgrade to Pro for unlimited custom domains.",
            )

    raw_domain = body.domain.lower().strip().rstrip(".")
    if not DOMAIN_REGEX.match(raw_domain):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid domain format. Example: mydomain.com or sub.mydomain.com",
        )

    from services.privacy_shield_service import is_public_site_domain

    if raw_domain == settings.inbox_domain or raw_domain in settings.accepted_domains:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot register platform system domains",
        )
    if is_public_site_domain(raw_domain, settings):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot register platform public website domain",
        )

    # Check if domain already registered
    existing_res = await db.execute(select(Domain).where(Domain.domain == raw_domain))
    existing = existing_res.scalar_one_or_none()
    if existing:
        if existing.owner_user_id == current_user.id:
            token = existing.verification_token or generate_domain_token()
            if not existing.verification_token:
                existing.verification_token = token
                await db.commit()
            return DomainCreatedResponse(
                id=existing.id,
                domain=existing.domain,
                is_verified=existing.is_verified,
                is_system_domain=existing.is_system_domain,
                region=existing.region,
                created_at=existing.created_at,
                health_status=existing.health_status,
                health_details=existing.health_details or {},
                last_health_check_at=existing.last_health_check_at,
                verification_token=token,
                dns_instructions=build_dns_instructions(raw_domain, token),
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This domain is already registered by another account",
            )

    token = generate_domain_token()
    domain_obj = Domain(
        domain=raw_domain,
        owner_user_id=current_user.id,
        is_verified=False,
        verification_token=token,
        is_system_domain=False,
        region=settings.region,
    )
    db.add(domain_obj)
    await db.flush()
    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="domain.create",
        resource_type="domain",
        resource_id=str(domain_obj.id),
        metadata={"domain": raw_domain},
    )
    await db.commit()
    await db.refresh(domain_obj)

    logger.info("custom_domain_registered", user_id=str(current_user.id), domain=raw_domain)

    return DomainCreatedResponse(
        id=domain_obj.id,
        domain=domain_obj.domain,
        is_verified=domain_obj.is_verified,
        is_system_domain=domain_obj.is_system_domain,
        region=domain_obj.region,
        created_at=domain_obj.created_at,
        health_status=domain_obj.health_status,
        health_details=domain_obj.health_details or {},
        last_health_check_at=domain_obj.last_health_check_at,
        verification_token=token,
        dns_instructions=build_dns_instructions(raw_domain, token),
    )


@router.get(
    "/clean-pool",
    response_model=list[CleanDomainOption],
    summary="List curated clean consumer domains available to paid plans with health badge",
)
async def list_clean_domain_pool(
    db: AsyncSession = Depends(get_db),
) -> list[CleanDomainOption]:
    """Return platform default and clean rotating consumer domains with cached health badges."""
    pool = await get_clean_pool_domains(db, settings)
    dom_rows = (await db.execute(select(Domain).where(Domain.domain.in_(pool)))).scalars().all()
    dom_map = {d.domain.lower(): d for d in dom_rows}
    options: list[CleanDomainOption] = []
    for idx, dom in enumerate(pool):
        kind = "default" if idx == 0 else "clean_pool"
        label = f"@{dom} ({'Primary' if idx == 0 else 'Clean Consumer Pool'})"
        cached = dom_map.get(dom.lower())
        bl = cached.blacklist_status if cached else ("listed" if check_disposable_risk(dom) else "clean")
        hs = cached.health_status if cached else "healthy"
        options.append(
            CleanDomainOption(
                domain=dom,
                kind=kind,
                label=label,
                blacklist_status=bl,
                health_status=hs,
            )
        )
    return options


@router.get(
    "",
    response_model=list[DomainResponse],
    summary="List custom domains",
)
async def list_custom_domains(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DomainResponse]:
    """List all custom domains owned by user with DNS instructions."""
    from billing.features import plan_has_feature

    if not current_user.plan or not plan_has_feature(current_user.plan, "custom_domains"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Custom domain access is not enabled on your plan. Upgrade to Plus or Pro.",
        )

    res = await db.execute(
        select(Domain)
        .where(Domain.owner_user_id == current_user.id)
        .order_by(Domain.created_at.desc())
    )
    domains = res.scalars().all()

    resp_list = []
    for d in domains:
        token = d.verification_token or ""
        resp_list.append(
            DomainResponse(
                id=d.id,
                domain=d.domain,
                is_verified=d.is_verified,
                is_system_domain=d.is_system_domain,
                region=d.region,
                created_at=d.created_at,
                health_status=d.health_status,
                health_details=d.health_details or {},
                is_disposable_risk=d.is_disposable_risk,
                blacklist_status=d.blacklist_status,
                blacklist_details=d.blacklist_details or {},
                smtp_latency_ms=d.smtp_latency_ms,
                last_health_check_at=d.last_health_check_at,
                dns_instructions=build_dns_instructions(d.domain, token) if token else [],
            )
        )
    return resp_list


@router.post(
    "/{domain_id}/verify",
    response_model=DomainVerifyResponse,
    summary="Verify custom domain ownership via DNS",
)
async def verify_custom_domain(
    domain_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DomainVerifyResponse:
    """Queries DNS TXT records to verify domain ownership challenge."""
    res = await db.execute(
        select(Domain).where(
            Domain.id == domain_id,
            Domain.owner_user_id == current_user.id,
        )
    )
    domain_obj = res.scalar_one_or_none()
    if not domain_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Domain not found")

    if domain_obj.is_verified:
        return DomainVerifyResponse(
            domain=domain_obj.domain,
            is_verified=True,
            message="Domain is already verified.",
        )

    if not domain_obj.verification_token:
        domain_obj.verification_token = generate_domain_token()
        await db.commit()

    is_valid, msg = verify_domain_dns(domain_obj.domain, domain_obj.verification_token)

    if is_valid:
        domain_obj.is_verified = True

        # Check regional route
        route_res = await db.execute(
            select(RegionalRoute).where(RegionalRoute.domain_id == domain_obj.id)
        )
        if not route_res.scalar_one_or_none():
            route = RegionalRoute(
                domain_id=domain_obj.id,
                region=domain_obj.region,
                mx_host=PLATFORM_MX_HOST,
                mx_priority=PLATFORM_MX_PRIORITY,
                is_active=True,
            )
            db.add(route)

        await record_audit_event(
            db,
            actor_user_id=current_user.id,
            action="domain.verify",
            resource_type="domain",
            resource_id=str(domain_obj.id),
            metadata={"domain": domain_obj.domain},
        )
        await db.commit()
        logger.info("custom_domain_verified", domain=domain_obj.domain, user_id=str(current_user.id))

    return DomainVerifyResponse(
        domain=domain_obj.domain,
        is_verified=is_valid,
        message=msg,
    )


@router.post(
    "/{domain_id}/health-check",
    response_model=DomainResponse,
    summary="Trigger immediate DNS MX and TXT health check",
)
async def trigger_domain_health_check(
    domain_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DomainResponse:
    """Manually pings DNS TXT and MX records to inspect domain health."""
    res = await db.execute(
        select(Domain).where(
            Domain.id == domain_id,
            Domain.owner_user_id == current_user.id,
        )
    )
    domain_obj = res.scalar_one_or_none()
    if not domain_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Domain not found")

    health = evaluate_domain_health(domain_obj.domain, domain_obj.verification_token)
    domain_obj.health_status = health["health_status"]
    domain_obj.health_details = health["health_details"]
    domain_obj.is_disposable_risk = health["is_disposable_risk"]
    domain_obj.blacklist_status = health["blacklist_status"]
    domain_obj.blacklist_details = health["blacklist_details"]
    domain_obj.smtp_latency_ms = health["smtp_latency_ms"]
    domain_obj.last_health_check_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(domain_obj)

    token = domain_obj.verification_token or ""
    return DomainResponse(
        id=domain_obj.id,
        domain=domain_obj.domain,
        is_verified=domain_obj.is_verified,
        is_system_domain=domain_obj.is_system_domain,
        region=domain_obj.region,
        created_at=domain_obj.created_at,
        health_status=domain_obj.health_status,
        health_details=domain_obj.health_details or {},
        is_disposable_risk=domain_obj.is_disposable_risk,
        blacklist_status=domain_obj.blacklist_status,
        blacklist_details=domain_obj.blacklist_details or {},
        smtp_latency_ms=domain_obj.smtp_latency_ms,
        last_health_check_at=domain_obj.last_health_check_at,
        dns_instructions=build_dns_instructions(domain_obj.domain, token) if token else [],
    )


@router.delete(
    "/{domain_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a custom domain",
)
async def delete_custom_domain(
    domain_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete custom domain and any associated regional routes."""
    res = await db.execute(
        select(Domain).where(
            Domain.id == domain_id,
            Domain.owner_user_id == current_user.id,
        )
    )
    domain_obj = res.scalar_one_or_none()
    if not domain_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Domain not found")

    await db.delete(domain_obj)
    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="domain.delete",
        resource_type="domain",
        resource_id=str(domain_id),
        metadata={"domain": domain_obj.domain},
    )
    await db.commit()
    logger.info("custom_domain_deleted", domain=domain_obj.domain, user_id=str(current_user.id))
