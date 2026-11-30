"""
Postfix spawn recipient policy daemon.
Communicates with Postfix smtpd_access_policy protocol on stdin/stdout
and delegates validation to FastAPI /internal/validate-recipient over HTTP.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

ENV_FILE = "/etc/postfix/env_urls.json"


def _validation_url() -> str:
    url = os.environ.get("RECIPIENT_VALIDATION_URL", "").strip()
    if url:
        return url
    try:
        with open(ENV_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
            if data.get("RECIPIENT_VALIDATION_URL"):
                return str(data["RECIPIENT_VALIDATION_URL"])
    except OSError:
        pass
    return "http://api:8000/internal/validate-recipient"


def _check_recipient(address: str, url: str) -> tuple[bool, str]:
    payload = json.dumps({"address": address}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("valid"):
                return True, ""
            return False, str(data.get("reason") or "Mailbox unavailable")
    except Exception:
        return False, "Temporary validation error"


def main() -> None:
    url = _validation_url()
    attrs: dict[str, str] = {}
    for raw_line in sys.stdin:
        line = raw_line.rstrip("\r\n")
        if line == "":
            recipient = attrs.get("recipient", "").strip().lower()
            if not recipient:
                sys.stdout.write("action=REJECT 550 5.1.1 Missing recipient\n\n")
            else:
                ok, reason = _check_recipient(recipient, url)
                if ok:
                    sys.stdout.write("action=DUNNO\n\n")
                else:
                    sys.stdout.write(f"action=REJECT 550 5.1.1 {reason}\n\n")
            sys.stdout.flush()
            attrs.clear()
        elif "=" in line:
            k, v = line.split("=", 1)
            attrs[k.strip()] = v.strip()


if __name__ == "__main__":
    main()
