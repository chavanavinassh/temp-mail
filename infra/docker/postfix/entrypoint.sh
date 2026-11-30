#!/usr/bin/env bash
set -euo pipefail

MYHOST="${POSTFIX_MYHOSTNAME:-mail.example.com}"
MYDOM="${POSTFIX_MYDOMAIN:-example.com}"
VAL_URL="${RECIPIENT_VALIDATION_URL:-http://api:8000/internal/validate-recipient}"
DELIV_URL="${INTERNAL_DELIVER_URL:-http://api:8000/internal/deliver-email}"

postconf -e "myhostname = ${MYHOST}"
postconf -e "mydomain = ${MYDOM}"
postconf -e "myorigin = ${MYDOM}"

# Allow Postfix virtual routing to consult /internal/validate-recipient for primary,
# clean-pool, wildcard *@handle.<domain>, and verified custom BYO domains.
printf "/.*/ OK\n" > /etc/postfix/virtual_domains.pcre

# Persist internal URLs so spawn/pipe scripts running as 'nobody' can read them cleanly
python3 - <<EOF
import json
with open("/etc/postfix/env_urls.json", "w", encoding="utf-8") as fh:
    json.dump({
        "RECIPIENT_VALIDATION_URL": "${VAL_URL}",
        "INTERNAL_DELIVER_URL": "${DELIV_URL}",
    }, fh)
EOF
chmod 644 /etc/postfix/env_urls.json

# Generate opportunistic TLS cert for inbound STARTTLS if no mounted cert exists
if [[ ! -f /etc/ssl/certs/postfix.crt || ! -f /etc/ssl/private/postfix.key ]]; then
  mkdir -p /etc/ssl/certs /etc/ssl/private
  openssl req -x509 -nodes -newkey rsa:2048 -days 3650 \
    -subj "/CN=${MYHOST}" \
    -keyout /etc/ssl/private/postfix.key \
    -out /etc/ssl/certs/postfix.crt >/dev/null 2>&1
  chmod 600 /etc/ssl/private/postfix.key
  chmod 644 /etc/ssl/certs/postfix.crt
fi

exec postfix start-fg
