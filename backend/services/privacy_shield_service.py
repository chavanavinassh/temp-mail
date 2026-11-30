"""
Privacy Shield domain & wildcard-subdomain resolution helpers.

Centralizes clean domain pool lookup, personal subdomain parsing
(e.g., anything@handle.shieldinbox.io), and automatic alias provisioning
so Postfix validation, inbound email processing, and API inbox creation
share one consistent rule set.
"""
from __future__ import annotations

import hashlib
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from typing import Any
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from billing.features import plan_has_feature, plan_wildcard_alias_cap
from config import Settings, get_settings
from models import Domain, Inbox, User

CANONICAL_PLANS: tuple[str, ...] = ("free", "personal", "plus", "pro")
_PLAN_ALIAS_MAP: dict[str, str] = {
    "basic": "personal",
    "premium": "plus",
    "business": "pro",
}


def normalize_plan_name(plan_name: str | None) -> str:
    raw = (plan_name or "free").lower().strip()
    return _PLAN_ALIAS_MAP.get(raw, raw)


def normalize_allowed_plans(plans: list[str] | None) -> list[str]:
    if not plans:
        return []
    seen = {normalize_plan_name(p) for p in plans if p}
    return [p for p in CANONICAL_PLANS if p in seen]


def effective_domain_plans(domain: Domain, primary_inbox_domain: str = "") -> list[str]:
    """Return the effective plan keys for an AdminDomainItem or system Domain row."""
    if domain.allowed_plans is not None:
        return normalize_allowed_plans(domain.allowed_plans)
    if not domain.is_system_domain:
        return []
    if domain.is_clean_pool and domain.domain.lower().strip() != primary_inbox_domain.lower().strip():
        return ["personal", "plus", "pro"]
    return list(CANONICAL_PLANS)


def get_reserved_public_domains(settings: Settings | None = None) -> set[str]:
    """
    Return normalized hostnames belonging to the public website (`PUBLIC_SITE_DOMAINS`
    and non-local `APP_ALLOWED_ORIGINS` hosts) so they can never be used as disposable domains.
    """
    cfg = settings or get_settings()
    reserved: set[str] = set()
    for dom in getattr(cfg, "public_site_domains", []) or []:
        clean = dom.lower().strip().rstrip(".")
        if clean:
            reserved.add(clean)
            if clean.startswith("www."):
                reserved.add(clean[4:])
            else:
                reserved.add(f"www.{clean}")

    for origin in getattr(cfg, "app_allowed_origins", []) or []:
        host = (urlparse(origin).hostname or "").lower().strip().rstrip(".")
        if host and host not in {"localhost", "127.0.0.1", "::1"}:
            reserved.add(host)
            if host.startswith("www."):
                reserved.add(host[4:])
            else:
                reserved.add(f"www.{host}")

    return reserved


def is_public_site_domain(domain: str, settings: Settings | None = None) -> bool:
    clean = (domain or "").lower().strip().rstrip(".")
    if not clean:
        return False
    return clean in get_reserved_public_domains(settings)

RESERVED_SUBDOMAINS = {
    "abuse", "admin", "administrator", "api", "app", "auth", "cdn",
    "dashboard", "docs", "help", "hostmaster", "imap", "internal",
    "mail", "mx", "ns1", "ns2", "pop", "postmaster", "root",
    "security", "staging", "static", "status", "support", "test",
    "webmail", "www",
}

SUBDOMAIN_REGEX = re.compile(r"^[a-z0-9]([a-z0-9-]{1,30}[a-z0-9])?$")

WILDCARD_ALIAS_SOFT_CAPS: dict[str, int] = {
    "free": 0,
    "personal": 100,
    "plus": 500,
    "pro": -1,  # unlimited
}


def generate_masked_alias(address: str, hint: str | None = None) -> tuple[str, str]:
    """
    Generate an unguessable opaque `+mask` sub-address mapped to an existing inbox.
    Returns `(masked_address, mask_token)`.
    """
    local_part, domain_part = address.split("@", 1)
    base_local = local_part.split("+", 1)[0]
    clean_hint = re.sub(r"[^a-z0-9]", "", (hint or "").lower())[:8]
    rand_hex = secrets.token_hex(4)
    mask_tag = f"m_{clean_hint}_{rand_hex}" if clean_hint else f"m_{rand_hex}"
    return f"{base_local}+{mask_tag}@{domain_part}", mask_tag


async def get_clean_pool_domains(db: AsyncSession, settings: Settings | None = None) -> list[str]:
    """Return deduplicated list of curated non-blocklisted platform consumer domains."""
    cfg = settings or get_settings()
    sys_res = await db.execute(
        select(Domain).where(Domain.is_system_domain == True)  # noqa: E712
    )
    disabled_domains = {
        d.domain.lower().strip()
        for d in sys_res.scalars().all()
        if d.health_status == "disabled"
    }

    seen: list[str] = []
    reserved = get_reserved_public_domains(cfg)
    for dom in [cfg.inbox_domain, *cfg.clean_pool_domains]:
        clean = dom.lower().strip()
        if clean and clean not in seen and clean not in disabled_domains and clean not in reserved:
            seen.append(clean)

    res = await db.execute(
        select(Domain.domain).where(
            Domain.is_clean_pool == True,  # noqa: E712
            Domain.is_verified == True,  # noqa: E712
            Domain.health_status != "disabled",
        )
    )
    for (dom_name,) in res.all():
        clean = dom_name.lower().strip()
        if clean and clean not in seen and clean not in reserved:
            seen.append(clean)

    return seen


async def get_all_platform_base_domains(db: AsyncSession, settings: Settings | None = None) -> list[str]:
    """Return all active platform base domains (config + verified active system/clean-pool DB domains)."""
    cfg = settings or get_settings()
    reserved = get_reserved_public_domains(cfg)
    clean_pool = await get_clean_pool_domains(db, cfg)
    res = await db.execute(
        select(Domain.domain).where(
            Domain.is_system_domain == True,  # noqa: E712
            Domain.is_verified == True,  # noqa: E712
            Domain.health_status != "disabled",
        )
    )
    db_sys = [row[0].lower().strip() for row in res.all() if row[0]]
    candidates = [cfg.inbox_domain.lower().strip(), *[d.lower().strip() for d in cfg.accepted_domains], *clean_pool, *db_sys]
    return list(dict.fromkeys(d for d in candidates if d and d not in reserved))


async def get_domains_for_plan(
    db: AsyncSession,
    plan_name: str,
    plan: Any | None = None,
    settings: Settings | None = None,
) -> list[dict[str, str]]:
    """
    Resolve active disposable domains available to a given subscription plan (`free`, `personal`, `plus`, `pro`).
    Respects Admin `Domain.allowed_plans` assignments and falls back cleanly to configured defaults.
    """
    cfg = settings or get_settings()
    norm_plan = normalize_plan_name(plan_name)
    reserved = get_reserved_public_domains(cfg)
    primary_dom = (cfg.inbox_domain or "").lower().strip()

    sys_res = await db.execute(
        select(Domain)
        .where(Domain.is_system_domain == True)  # noqa: E712
        .order_by(Domain.created_at.asc())
    )
    sys_rows = sys_res.scalars().all()
    sys_map: dict[str, Domain] = {d.domain.lower().strip(): d for d in sys_rows}

    entries: list[dict[str, str]] = []
    seen: set[str] = set()

    def _add(dom: str, kind: str) -> None:
        clean = dom.lower().strip()
        if clean and clean not in seen and clean not in reserved:
            seen.add(clean)
            entries.append({"domain": clean, "kind": kind})

    # 1. Check configured primary INBOX_DOMAIN (with optional DB plan restriction override)
    if primary_dom and primary_dom not in reserved:
        db_primary = sys_map.get(primary_dom)
        if db_primary is not None:
            if db_primary.is_verified and db_primary.health_status != "disabled":
                allowed = (
                    normalize_allowed_plans(db_primary.allowed_plans)
                    if db_primary.allowed_plans is not None
                    else list(CANONICAL_PLANS)
                )
                if norm_plan in allowed:
                    _add(primary_dom, "default")
        else:
            _add(primary_dom, "default")

    # 2. Admin-managed verified active system domains assigned to this plan
    for d in sys_rows:
        dom_key = d.domain.lower().strip()
        if dom_key in seen or not d.is_verified or d.health_status == "disabled":
            continue
        if d.allowed_plans is not None:
            if norm_plan in normalize_allowed_plans(d.allowed_plans):
                kind = "clean_pool" if d.is_clean_pool else ("default" if not entries else "plan_domain")
                _add(dom_key, kind)
        elif d.is_clean_pool and plan is not None and plan_has_feature(plan, "clean_domain_pool"):
            _add(dom_key, "clean_pool")

    # 3. Config clean_pool_domains (when not overridden by a DB row)
    has_clean_pool = plan is not None and plan_has_feature(plan, "clean_domain_pool")
    for dom in cfg.clean_pool_domains:
        clean = dom.lower().strip()
        if not clean or clean in seen or clean in sys_map:
            continue
        if has_clean_pool:
            _add(clean, "clean_pool")

    return entries


def parse_subdomain_handle(
    domain_part: str,
    candidate_bases: list[str],
) -> str | None:
    """
    If `domain_part` matches `<handle>.<base>` where `<base>` is a known platform
    or clean-pool domain, return normalized `<handle>`; otherwise None.
    """
    dom = domain_part.lower().strip()
    for base in candidate_bases:
        suffix = f".{base.lower().strip()}"
        if dom.endswith(suffix) and len(dom) > len(suffix):
            handle = dom[: -len(suffix)]
            if SUBDOMAIN_REGEX.match(handle):
                return handle
    return None


async def resolve_recipient_target(
    clean_address: str,
    db: AsyncSession,
    *,
    auto_create: bool = False,
) -> tuple[Inbox | None, User | None, str | None]:
    """
    Resolve an incoming email recipient address to an active Inbox (exact match)
    or an eligible user's wildcard private subdomain (Personal / Plus Family / Pro).

    Returns `(inbox, subdomain_owner, error_reason)`.
    `error_reason` is one of None, `"inbox_paused"`, `"inbox_quota_exceeded"`,
    `"inbox_not_found"`.
    """
    res = await db.execute(
        select(Inbox).where(
            Inbox.address == clean_address,
            Inbox.status == "active",
        )
    )
    inbox = res.scalar_one_or_none()
    if inbox:
        if inbox.is_paused:
            return inbox, None, "inbox_paused"
        return inbox, None, None

    if "@" not in clean_address:
        return None, None, "inbox_not_found"

    local_part, domain_part = clean_address.split("@", 1)
    cfg = get_settings()
    bases = await get_all_platform_base_domains(db, cfg)
    handle = parse_subdomain_handle(domain_part, bases)
    if not handle:
        return None, None, "inbox_not_found"

    owner_res = await db.execute(
        select(User)
        .options(selectinload(User.plan))
        .where(
            User.alias_subdomain == handle,
            User.is_active == True,  # noqa: E712
        )
    )
    owner = owner_res.scalar_one_or_none()
    if not owner or not owner.plan or not plan_has_feature(owner.plan, "private_subdomain"):
        return None, None, "inbox_not_found"

    count_res = await db.execute(
        select(func.count(Inbox.id)).where(
            Inbox.user_id == owner.id,
            Inbox.status == "active",
        )
    )
    active_count = count_res.scalar() or 0
    if active_count >= owner.plan.max_inboxes:
        return None, owner, "inbox_quota_exceeded"

    soft_cap = plan_wildcard_alias_cap(owner.plan)
    if soft_cap >= 0:
        sub_count_res = await db.execute(
            select(func.count(Inbox.id)).where(
                Inbox.user_id == owner.id,
                Inbox.status == "active",
                Inbox.address.ilike(f"%@{handle}.%"),
            )
        )
        if (sub_count_res.scalar() or 0) >= soft_cap:
            return None, owner, "wildcard_alias_cap_exceeded"

    if not auto_create:
        return None, owner, None

    raw_token = secrets.token_urlsafe(32)
    new_inbox = Inbox(
        id=uuid.uuid4(),
        address=clean_address,
        user_id=owner.id,
        access_token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
        plan_type=owner.plan.name,
        status="active",
        region=owner.region,
        expires_at=datetime.now(UTC) + timedelta(seconds=owner.plan.retention_seconds),
        custom_label=f"Subdomain: {local_part[:60]}",
        forwarding_enabled=bool(owner.forwarding_enabled),
    )
    db.add(new_inbox)
    await db.flush()
    return new_inbox, owner, None
