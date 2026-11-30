"""
Postfix pipe delivery script.
Called by Postfix when a valid message arrives for a recipient.
Reads raw RFC 822 email bytes from stdin and forwards base64 payload to the internal API
which enqueues Celery processing cleanly with zero Postgres/Celery libs inside Postfix.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import urllib.error
import urllib.request

ENV_FILE = "/etc/postfix/env_urls.json"
EX_TEMPFAIL = 75


def _deliver_url() -> str:
    url = os.environ.get("INTERNAL_DELIVER_URL", "").strip()
    if url:
        return url
    try:
        with open(ENV_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
            if data.get("INTERNAL_DELIVER_URL"):
                return str(data["INTERNAL_DELIVER_URL"])
    except OSError:
        pass
    return "http://api:8000/internal/deliver-email"


def main() -> None:
    if len(sys.argv) < 2:
        sys.stderr.write("Usage: deliver_to_worker.py <recipient_address>\n")
        sys.exit(1)

    recipient = sys.argv[1]
    raw_bytes = sys.stdin.buffer.read()
    if not raw_bytes:
        sys.stderr.write("No data received from Postfix\n")
        sys.exit(1)

    raw_b64 = base64.b64encode(raw_bytes).decode("ascii")
    payload = json.dumps({"raw_b64": raw_b64, "recipient": recipient}).encode("utf-8")
    req = urllib.request.Request(
        _deliver_url(),
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            if resp.status in (200, 202):
                sys.exit(0)
            sys.stderr.write(f"Unexpected status {resp.status} from internal deliver API\n")
            sys.exit(EX_TEMPFAIL)
    except Exception as exc:
        sys.stderr.write(f"Failed delivering inbound message: {exc}\n")
        sys.exit(EX_TEMPFAIL)


if __name__ == "__main__":
    main()
