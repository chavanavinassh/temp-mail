"""
Domain verification service.

Uses dnspython to query DNS TXT records for custom domain ownership challenges.
Verifies MX records point to the receive-only mail gateway.
"""
from __future__ import annotations

import secrets

import dns.resolver
import structlog

from schemas import DnsInstruction

logger = structlog.get_logger(__name__)

PLATFORM_MX_HOST = "in-1-mx.mail.example.com"
PLATFORM_MX_PRIORITY = 10


def generate_domain_token() -> str:
    """Generate a 32-character hexadecimal verification challenge token."""
    return secrets.token_hex(16)


def build_dns_instructions(domain: str, token: str) -> list[DnsInstruction]:
    """Generate the DNS instructions list required for the domain."""
    return [
        DnsInstruction(
            record_type="TXT",
            host=f"_tempmail-challenge.{domain}",
            value=f"tempmail-verify={token}",
            purpose="Domain ownership challenge",
        ),
        DnsInstruction(
            record_type="MX",
            host="@",
            value=PLATFORM_MX_HOST,
            priority=PLATFORM_MX_PRIORITY,
            purpose="Receive-only mail routing to platform",
        ),
    ]


def verify_domain_dns(domain: str, expected_token: str) -> tuple[bool, str]:
    """
    Perform DNS TXT lookup to verify domain ownership.
    Checks:
    1. _tempmail-challenge.<domain>
    2. <domain> (root TXT)
    Looks for the string: 'tempmail-verify=<expected_token>'
    """
    domain = domain.lower().strip()
    target_value = f"tempmail-verify={expected_token}"
    hosts_to_try = [f"_tempmail-challenge.{domain}", domain]

    resolver = dns.resolver.Resolver()
    resolver.timeout = 5.0
    resolver.lifetime = 5.0

    records_found: list[str] = []

    for host in hosts_to_try:
        try:
            answers = resolver.resolve(host, "TXT")
            for rdata in answers:
                for txt_bytes in rdata.strings:
                    txt_str = txt_bytes.decode("utf-8", errors="ignore").strip("\"'")
                    records_found.append(txt_str)
                    if target_value in txt_str or txt_str == target_value:
                        logger.info("domain_txt_verified", domain=domain, host=host)
                        return True, "Domain ownership verified successfully via TXT challenge."
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer, dns.resolver.NoNameservers):
            continue
        except dns.exception.Timeout:
            logger.warning("domain_dns_timeout", domain=domain, host=host)
            return False, "DNS resolution timed out. Please allow DNS propagation and try again."
        except Exception as exc:
            logger.warning("domain_dns_query_failed", domain=domain, host=host, error=str(exc))
            continue

    msg = (
        f"Verification TXT record not found for {domain}. "
        f"Expected TXT record on '_tempmail-challenge.{domain}' with value '{target_value}'."
    )
    if records_found:
        msg += f" Found existing TXT: {', '.join(records_found[:3])}"

    return False, msg


def check_domain_mx(domain: str) -> tuple[bool, list[str]]:
    """Check whether domain has an MX record pointing to platform MX host."""
    domain = domain.lower().strip()
    resolver = dns.resolver.Resolver()
    resolver.timeout = 5.0
    resolver.lifetime = 5.0

    mx_records: list[str] = []
    try:
        answers = resolver.resolve(domain, "MX")
        for rdata in answers:
            host_str = str(rdata.exchange).rstrip(".").lower()
            mx_records.append(f"{rdata.preference} {host_str}")
            if host_str == PLATFORM_MX_HOST.lower():
                return True, mx_records
        return False, mx_records
    except Exception:
        return False, []
