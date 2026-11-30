"""
Domain DNS Health Celery Worker.

Periodically inspects all verified custom domains to verify that:
1. The domain ownership TXT verification challenge record is still present and valid.
2. The domain MX record points to the platform receive-only mail gateway.

Alerts / Statuses:
- healthy: Both TXT ownership and MX routing are fully functional.
- warning: TXT is verified, but MX routing is missing or pointing elsewhere.
- error: TXT ownership challenge failed, NXDOMAIN, or DNS lookup timed out.
"""
from __future__ import annotations

import asyncio
import os
import socket
import time
from datetime import UTC, datetime
from typing import Any

import dns.resolver
import structlog
from sqlalchemy import select

from database import AsyncSessionLocal
from models import Domain
from services.domain_service import check_domain_mx, verify_domain_dns
from workers.celery_app import celery_app

logger = structlog.get_logger(__name__)

# Known public disposable email domain signatures
KNOWN_DISPOSABLE_DOMAINS = {
    "tempmail.com",
    "throwawaymail.com",
    "guerrillamail.com",
    "mailinator.com",
    "sharklasers.com",
    "10minutemail.com",
    "yopmail.com",
    "trashmail.com",
    "getairmail.com",
    "mohmal.com",
    "dispostable.com",
}


def check_disposable_risk(domain_name: str) -> bool:
    """Checks if domain name matches known disposable blocklists."""
    dom_lower = domain_name.lower().strip()
    return dom_lower in KNOWN_DISPOSABLE_DOMAINS or any(
        dom_lower.endswith(f".{d}") for d in KNOWN_DISPOSABLE_DOMAINS
    )


def _query_dnsbl(zone: str, domain_name: str) -> str:
    """Query a DNSBL zone safely with a short timeout; return 'listed' or 'clean'."""
    try:
        resolver = dns.resolver.Resolver(configure=True)
        resolver.lifetime = 1.5
        resolver.timeout = 1.5
        answers = resolver.resolve(f"{domain_name}.{zone}", "A")
        if answers:
            return "listed"
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return "clean"
    except Exception:
        return "clean"
    return "clean"


def check_domain_blacklist(domain_name: str) -> tuple[str, dict[str, Any]]:
    """Check DNSBL reputation status across public Spamhaus/SORBS zones."""
    dom_lower = domain_name.lower().strip()
    if check_disposable_risk(dom_lower):
        return "listed", {"spamhaus": "listed", "sorbs": "clean"}

    if os.getenv("EGRESS_LOCKDOWN", "").lower() in ("1", "true", "yes"):
        return "clean", {"spamhaus": "clean", "sorbs": "clean"}

    spamhaus_res = _query_dnsbl("dbl.spamhaus.org", dom_lower)
    sorbs_res = _query_dnsbl("dnsbl.sorbs.net", dom_lower)
    status = "listed" if "listed" in (spamhaus_res, sorbs_res) else "clean"
    return status, {"spamhaus": spamhaus_res, "sorbs": sorbs_res}


def measure_smtp_latency(mx_host: str | None) -> float | None:
    """Measures TCP connect latency to SMTP port 25 unless egress lockdown is active."""
    if not mx_host or os.getenv("EGRESS_LOCKDOWN", "").lower() in ("1", "true", "yes"):
        return None
    try:
        start = time.perf_counter()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(1.5)
        sock.connect((mx_host, 25))
        sock.close()
        return round((time.perf_counter() - start) * 1000, 2)
    except Exception:
        return None


def evaluate_domain_health(domain_name: str, verification_token: str | None) -> dict[str, Any]:
    """
    Evaluates TXT challenge, MX routing, disposable risk, and DNSBL reputation.
    """
    if not verification_token:
        return {
            "health_status": "error",
            "health_details": {
                "txt_valid": False,
                "txt_message": "Missing verification token",
                "mx_valid": False,
                "mx_records": [],
                "checked_at": datetime.now(UTC).isoformat(),
            },
            "is_disposable_risk": False,
            "blacklist_status": "clean",
            "blacklist_details": {"spamhaus": "clean", "sorbs": "clean"},
            "smtp_latency_ms": None,
        }

    # 1. Check TXT Challenge
    txt_valid, txt_msg = verify_domain_dns(domain_name, verification_token)

    # 2. Check MX Record
    mx_valid, mx_records = check_domain_mx(domain_name)

    # 3. Disposable Risk
    is_disposable = check_disposable_risk(domain_name)

    # 4. Blacklist Check
    bl_status, bl_details = check_domain_blacklist(domain_name)

    # 5. Measure SMTP latency
    first_mx = None
    if mx_records:
        rec = mx_records[0]
        if isinstance(rec, dict):
            first_mx = rec.get("host")
        elif isinstance(rec, str):
            first_mx = rec.split()[-1]
    smtp_latency = measure_smtp_latency(first_mx)

    if txt_valid and mx_valid:
        status = "healthy"
    elif txt_valid and not mx_valid:
        status = "warning"
    else:
        status = "error"

    details = {
        "txt_valid": txt_valid,
        "txt_message": txt_msg,
        "mx_valid": mx_valid,
        "mx_records": mx_records,
        "checked_at": datetime.now(UTC).isoformat(),
    }

    return {
        "health_status": status,
        "health_details": details,
        "is_disposable_risk": is_disposable,
        "blacklist_status": bl_status,
        "blacklist_details": bl_details,
        "smtp_latency_ms": smtp_latency,
    }


async def _async_check_all_domains() -> dict[str, int]:
    """Async database worker checking each verified domain."""
    counts = {"checked": 0, "healthy": 0, "warning": 0, "error": 0}

    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Domain).where(
                Domain.is_verified == True,  # noqa: E712
                Domain.is_system_domain == False,  # noqa: E712
            )
        )
        domains = result.scalars().all()

        for domain in domains:
            health = evaluate_domain_health(domain.domain, domain.verification_token)
            domain.health_status = health["health_status"]
            domain.health_details = health["health_details"]
            domain.is_disposable_risk = health["is_disposable_risk"]
            domain.blacklist_status = health["blacklist_status"]
            domain.blacklist_details = health["blacklist_details"]
            domain.smtp_latency_ms = health["smtp_latency_ms"]
            domain.last_health_check_at = datetime.now(UTC)

            counts["checked"] += 1
            counts[health["health_status"]] += 1

            logger.info(
                "domain_dns_health_evaluated",
                domain=domain.domain,
                status=domain.health_status,
            )

        await db.commit()

    return counts


@celery_app.task(name="workers.domain_health_worker.check_all_domains_health")
def check_all_domains_health() -> dict[str, int]:
    """Celery task entry point."""
    logger.info("starting_scheduled_domain_dns_health_check")
    return asyncio.run(_async_check_all_domains())
