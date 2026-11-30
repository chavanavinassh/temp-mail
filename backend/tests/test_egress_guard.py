"""
Tests for Zero Outbound SMTP Architecture and Egress Lockdown Enforcement.
Validates that:
1. No outbound SMTP client libraries or routines exist in the backend.
2. Firewall lockdown scripts include strict egress blocking for ports 25, 465, 587, 2525.
3. DNS configuration specifies negative SPF ('v=spf1 -all') and strict DMARC ('p=reject').
4. The negative-alert metric OUTBOUND_SMTP_ATTEMPTS_TOTAL functions correctly.
"""
from __future__ import annotations

from pathlib import Path

from metrics import OUTBOUND_SMTP_ATTEMPTS_TOTAL

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def test_no_outbound_smtp_in_backend():
    """Verify smtplib / aiosmtplib / sendmail are not imported or used in backend code."""
    backend_dir = PROJECT_ROOT / "backend"
    forbidden_terms = ["smtplib", "aiosmtplib", "sendmail"]

    for py_file in backend_dir.rglob("*.py"):
        if "tests" in py_file.parts or ".venv" in py_file.parts:
            continue
        content = py_file.read_text(encoding="utf-8")
        for term in forbidden_terms:
            assert term not in content, f"Forbidden outbound term '{term}' found in {py_file}"


def test_egress_lockdown_shell_script():
    """Verify Linux egress lockdown script contains all SMTP submission ports and negative logging."""
    script_path = PROJECT_ROOT / "infra" / "scripts" / "egress_lockdown.sh"
    assert script_path.exists(), "infra/scripts/egress_lockdown.sh must exist"

    content = script_path.read_text(encoding="utf-8")
    assert "25" in content
    assert "465" in content
    assert "587" in content
    assert "2525" in content
    assert "[SMTP-EGRESS-BLOCKED]" in content
    assert "OUTPUT" in content
    assert "FORWARD" in content


def test_egress_lockdown_powershell_script():
    """Verify Windows PowerShell egress lockdown script configures outbound block rules."""
    script_path = PROJECT_ROOT / "infra" / "scripts" / "egress_lockdown.ps1"
    assert script_path.exists(), "infra/scripts/egress_lockdown.ps1 must exist"

    content = script_path.read_text(encoding="utf-8")
    assert "New-NetFirewallRule" in content
    assert "Outbound" in content
    assert "Block" in content
    assert "465" in content
    assert "587" in content


def test_dns_zone_negative_spf_and_dmarc():
    """Verify DNS zone file enforces negative SPF and strict DMARC rejection."""
    zone_path = PROJECT_ROOT / "infra" / "dns" / "mail.example.com.zone"
    assert zone_path.exists(), "infra/dns/mail.example.com.zone must exist"

    content = zone_path.read_text(encoding="utf-8")
    # Strict negative SPF declaring 0 authorized outbound senders
    assert '"v=spf1 -all"' in content
    # Strict DMARC rejection
    assert "v=DMARC1; p=reject" in content
    # MTA-STS TLS enforcement
    assert "v=STSv1" in content


def test_mta_sts_policy_file():
    """Verify RFC 8461 MTA-STS policy file enforces TLS."""
    sts_path = PROJECT_ROOT / "infra" / "dns" / "mta-sts.txt"
    assert sts_path.exists(), "infra/dns/mta-sts.txt must exist"

    content = sts_path.read_text(encoding="utf-8")
    assert "mode: enforce" in content
    assert "mx: in-1-mx.mail.example.com" in content


def test_negative_alert_counter_increments():
    """Verify OUTBOUND_SMTP_ATTEMPTS_TOTAL can be incremented when an egress attempt is detected."""
    before = OUTBOUND_SMTP_ATTEMPTS_TOTAL._value.get()
    # Simulate an egress attempt intercepted by an iptables/application guard
    OUTBOUND_SMTP_ATTEMPTS_TOTAL.inc()
    after = OUTBOUND_SMTP_ATTEMPTS_TOTAL._value.get()
    assert after == before + 1
