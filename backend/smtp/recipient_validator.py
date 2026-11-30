"""
Postfix recipient validation script.

Called by Postfix via the pipe transport or policy daemon to validate
whether a recipient address belongs to an active, non-expired inbox.

Usage (called from Postfix main.cf):
  smtpd_recipient_restrictions = check_policy_service unix:private/recipient_policy

This script POSTs to the internal FastAPI endpoint and returns the
Postfix policy response format.

Security:
- Only accepts requests from Postfix (loopback/Unix socket).
- Never logs email body content.
- Returns REJECT for unknown or expired addresses.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request

VALIDATION_URL = os.environ.get(
    "RECIPIENT_VALIDATION_URL", "http://api:8000/internal/validate-recipient"
)


def validate(recipient: str) -> bool:
    if not (VALIDATION_URL.startswith("http://") or VALIDATION_URL.startswith("https://")):
        return False

    payload = json.dumps({"address": recipient.lower().strip()}).encode()
    req = urllib.request.Request(
        VALIDATION_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:  # nosec B310: Scheme verified above
            data = json.loads(resp.read())
            return bool(data.get("valid", False))
    except Exception as e:
        # On error, REJECT to be safe (fail-closed)
        sys.stderr.write(f"recipient_validator error: {e}\n")
        return False


def main() -> None:
    """
    Reads Postfix policy protocol lines from stdin, responds with action.
    Protocol: key=value lines, blank line = end of request.
    """
    request: dict[str, str] = {}
    for line in sys.stdin:
        line = line.strip()
        if not line:
            # End of request
            recipient = request.get("recipient", "")
            if validate(recipient):
                sys.stdout.write("action=dunno\n\n")
            else:
                sys.stdout.write("action=REJECT Unknown recipient\n\n")
            sys.stdout.flush()
            request = {}
        elif "=" in line:
            key, _, value = line.partition("=")
            request[key.strip()] = value.strip()


if __name__ == "__main__":
    main()
