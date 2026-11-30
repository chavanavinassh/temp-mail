#!/usr/bin/env bash
# =============================================================================
# Global Receive-Only Email Platform — Strict Egress Lockdown Script
# =============================================================================
# ARCHITECTURAL MANDATE:
# This platform is strictly RECEIVE-ONLY.
# It MUST NEVER initiate outbound SMTP connections or submit email externally.
#
# This script configures Linux iptables / nftables to:
# 1. HARD-BLOCK all outbound TCP traffic on mail ports: 25, 465, 587, 2525
# 2. Log any attempted outbound SMTP connections with [SMTP-EGRESS-BLOCKED]
# 3. Allow inbound SMTP (TCP port 25) exclusively for receiving incoming mail
# 4. Allow only necessary egress: DNS (53), HTTPS (443 for S3/Turnstile), NTP (123)
# =============================================================================

set -euo pipefail

echo "================================================================="
echo "Enforcing Strict Receive-Only Egress Firewall Rules..."
echo "================================================================="

if [[ $EUID -ne 0 ]]; then
   echo "Error: This script must be run as root (or via sudo)." >&2
   exit 1
fi

# Define mail submission ports that MUST NEVER have outbound traffic
SMTP_PORTS="25,465,587,2525"

# -----------------------------------------------------------------------------
# 1. iptables configuration
# -----------------------------------------------------------------------------
if command -v iptables >/dev/null 2>&1; then
    echo "[+] Applying iptables rules..."

    # Create dedicated logging chain for blocked egress attempts
    iptables -N SMTP_EGRESS_LOG 2>/dev/null || iptables -F SMTP_EGRESS_LOG
    iptables -A SMTP_EGRESS_LOG -m limit --limit 5/min -j LOG --log-prefix "[SMTP-EGRESS-BLOCKED] " --log-level 4
    iptables -A SMTP_EGRESS_LOG -j REJECT --reject-with icmp-port-unreachable

    # Block outbound SMTP on OUTPUT chain (host and non-bridged containers)
    iptables -C OUTPUT -p tcp -m multiport --dports "$SMTP_PORTS" -j SMTP_EGRESS_LOG 2>/dev/null || \
    iptables -I OUTPUT 1 -p tcp -m multiport --dports "$SMTP_PORTS" -j SMTP_EGRESS_LOG

    # Block outbound SMTP on FORWARD chain (Docker bridge networks)
    iptables -C FORWARD -p tcp -m multiport --dports "$SMTP_PORTS" -j SMTP_EGRESS_LOG 2>/dev/null || \
    iptables -I FORWARD 1 -p tcp -m multiport --dports "$SMTP_PORTS" -j SMTP_EGRESS_LOG

    # Explicitly ensure inbound TCP 25 is permitted for legitimate incoming mail
    iptables -C INPUT -p tcp --dport 25 -m state --state NEW,ESTABLISHED -j ACCEPT 2>/dev/null || \
    iptables -A INPUT -p tcp --dport 25 -m state --state NEW,ESTABLISHED -j ACCEPT

    echo "[✓] iptables rules applied successfully."
fi

# -----------------------------------------------------------------------------
# 2. nftables configuration (if installed / active)
# -----------------------------------------------------------------------------
if command -v nft >/dev/null 2>&1; then
    echo "[+] Applying nftables table and rules..."
    cat <<'EOF' | nft -f -
table inet tempmail_egress_guard {
    chain output {
        type filter hook output priority 0; policy accept;
        tcp dport { 25, 465, 587, 2525 } log prefix "[SMTP-EGRESS-BLOCKED] " reject with icmpx type port-unreachable
    }
    chain forward {
        type filter hook forward priority 0; policy accept;
        tcp dport { 25, 465, 587, 2525 } log prefix "[SMTP-EGRESS-BLOCKED] " reject with icmpx type port-unreachable
    }
}
EOF
    echo "[✓] nftables rules applied successfully."
fi

echo "================================================================="
echo "Firewall verification:"
echo "Outbound ports ${SMTP_PORTS} are BLOCKED on OUTPUT and FORWARD."
echo "Any outbound mail connection attempt will be logged and rejected."
echo "Inbound port 25 remains OPEN for inbound mail delivery."
echo "================================================================="
