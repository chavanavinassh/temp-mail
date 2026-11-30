#!/usr/bin/env python3
"""
TempMail CLI (`tempmail`).

A lightweight, zero-dependency command-line interface for the TempMail disposable email platform.
Ideal for terminal power users, QA engineers, and automated CI/CD pipelines.

Usage:
    tempmail create [--alias ALIAS] [--domain DOMAIN] [--label LABEL]
    tempmail status
    tempmail messages [--search QUERY] [--otp-only]
    tempmail read <message-id>
    tempmail wait-otp [--timeout SECONDS]
    tempmail wait-link [--timeout SECONDS]
    tempmail export <message-id> [-o output.eml]
    tempmail delete
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_API_URL = os.environ.get("TEMPMAIL_API_URL", "http://localhost:8000/api/v1").rstrip("/")
CONFIG_DIR = Path.home() / ".tempmail"
SESSION_FILE = CONFIG_DIR / "session.json"

_OTP_RE = re.compile(r"\b\d{4,8}\b")
_VERIFY_LINK_RE = re.compile(
    r"https?://[^\s\"'<>]+(?:verify|confirm|activate|token|code)[^\s\"'<>]*",
    re.IGNORECASE,
)


def load_session() -> dict[str, Any] | None:
    if SESSION_FILE.exists():
        try:
            with open(SESSION_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError):
            return None
    return None


def save_session(session_data: dict[str, Any]) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(SESSION_FILE, "w", encoding="utf-8") as f:
        json.dump(session_data, f, indent=2)


def clear_session() -> None:
    if SESSION_FILE.exists():
        try:
            SESSION_FILE.unlink()
        except OSError:
            pass


class TempMailApi:
    """Zero-dependency HTTP client using urllib."""

    def __init__(self, base_url: str = DEFAULT_API_URL, api_key: str | None = None, token: str | None = None):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key or os.environ.get("TEMPMAIL_API_KEY")
        self.token = token

    def _request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self.base_url}{path}"
        if params:
            url += f"?{urllib.parse.urlencode(params)}"

        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("User-Agent", "TempMail-CLI/1.0")
        req.add_header("Accept", "application/json")

        if data is not None:
            req.add_header("Content-Type", "application/json")

        if self.api_key:
            req.add_header("X-API-Key", self.api_key)

        token = self.token
        if not token:
            session = load_session()
            if session:
                token = session.get("access_token")

        if token:
            req.add_header("X-Inbox-Token", token)
            req.add_header("Authorization", f"Bearer {token}")

        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                content_type = resp.headers.get("Content-Type", "")
                raw = resp.read()
                if "application/json" in content_type:
                    return json.loads(raw.decode("utf-8"))
                return raw.decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            try:
                err_json = json.loads(err_body)
                msg = err_json.get("detail", err_body)
            except (json.JSONDecodeError, KeyError, ValueError):
                msg = err_body
            raise RuntimeError(f"API Error {exc.code}: {msg}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Connection Error: {exc.reason}") from exc


def cmd_create(args: argparse.Namespace, api: TempMailApi) -> None:
    payload: dict[str, Any] = {}
    if args.alias:
        payload["custom_alias"] = args.alias
    if args.label:
        payload["custom_label"] = args.label
    if args.domain:
        payload["domain"] = args.domain

    path = "/users/me/inboxes" if api.api_key else "/inboxes"
    res = api._request("POST", path, body=payload)

    save_session({
        "id": res["id"],
        "address": res["address"],
        "access_token": res.get("access_token"),
        "expires_at": res["expires_at"],
        "api_url": api.base_url,
    })

    if sys.stdout.isatty():
        print("\033[92m✓ Temporary inbox created!\033[0m")
        print(f"  Address:     \033[1m{res['address']}\033[0m")
        print(f"  Inbox ID:    {res['id']}")
        print(f"  Expires At:  {res['expires_at']}")
        if res.get("access_token"):
            print(f"  Token:       {res['access_token']}")
        print("\nSaved to active session (~/.tempmail/session.json)")
    else:
        print(res["address"])


def cmd_status(args: argparse.Namespace, api: TempMailApi) -> None:
    session = load_session()
    if not session:
        print("No active inbox session. Create one with `tempmail create`.", file=sys.stderr)
        sys.exit(1)

    print("Active TempMail Session:")
    print(f"  Address:     {session.get('address')}")
    print(f"  Inbox ID:    {session.get('id')}")
    print(f"  Expires At:  {session.get('expires_at')}")
    print(f"  API URL:     {session.get('api_url')}")


def cmd_messages(args: argparse.Namespace, api: TempMailApi) -> None:
    session = load_session()
    inbox_id = args.inbox_id or (session.get("id") if session else None)
    if not inbox_id:
        print("Error: Inbox ID required (pass --inbox or run `tempmail create` first).", file=sys.stderr)
        sys.exit(1)

    params: dict[str, Any] = {}
    if args.search:
        params["search"] = args.search
    if args.otp_only:
        params["otp_only"] = "true"

    messages = api._request("GET", f"/inboxes/{inbox_id}/messages", params=params)

    if not messages:
        print("📭 No messages received yet.")
        return

    print(f"Received {len(messages)} message(s):\n")
    for msg in messages:
        badges = []
        if msg.get("otp_detected"):
            badges.append("[OTP]")
        if msg.get("verification_link_detected"):
            badges.append("[VERIFY]")
        if msg.get("tracking_pixels_stripped", 0) > 0:
            badges.append(f"[{msg['tracking_pixels_stripped']} Pixels Blocked]")
        if msg.get("is_spam"):
            badges.append("[SPAM]")

        badge_str = " ".join(badges)
        print(f"• ID: {msg['id']}")
        print(f"  From:    {msg.get('from_address')}")
        print(f"  Subject: {msg.get('subject') or '(no subject)'} {badge_str}")
        print(f"  Time:    {msg.get('received_at')}\n")


def cmd_read(args: argparse.Namespace, api: TempMailApi) -> None:
    msg = api._request("GET", f"/messages/{args.message_id}")

    print("=" * 60)
    print(f"Subject: {msg.get('subject') or '(no subject)'}")
    print(f"From:    {msg.get('from_address')}")
    print(f"To:      {msg.get('to_address')}")
    print(f"Date:    {msg.get('received_at')}")
    if msg.get("tracking_pixels_stripped", 0) > 0:
        print(f"Privacy: 🛡️ {msg['tracking_pixels_stripped']} tracking pixel(s) blocked")
    print("=" * 60)
    print("\nBody:")
    if msg.get("body_text"):
        print(msg["body_text"])
    elif msg.get("body_html"):
        print(msg["body_html"])
    else:
        print("(No body content)")
    print("=" * 60)


def cmd_wait_otp(args: argparse.Namespace, api: TempMailApi) -> None:
    session = load_session()
    inbox_id = args.inbox_id or (session.get("id") if session else None)
    if not inbox_id:
        print("Error: Inbox ID required (pass --inbox or run `tempmail create` first).", file=sys.stderr)
        sys.exit(1)

    timeout = args.timeout
    deadline = time.time() + timeout
    poll_interval = 2.0
    seen_ids: set[str] = set()

    if sys.stdout.isatty():
        print(f"Waiting up to {timeout}s for incoming OTP email...", file=sys.stderr)

    while time.time() < deadline:
        try:
            messages = api._request("GET", f"/inboxes/{inbox_id}/messages")
            for msg in messages:
                m_id = msg.get("id")
                if not m_id or m_id in seen_ids:
                    continue

                detail = api._request("GET", f"/messages/{m_id}")
                seen_ids.add(m_id)

                search_text = (
                    (detail.get("subject") or "")
                    + " "
                    + (detail.get("body_text") or "")
                    + " "
                    + (detail.get("body_html") or "")
                )
                match = _OTP_RE.search(search_text)
                if match:
                    otp_code = match.group(0)
                    if sys.stdout.isatty():
                        print(f"\033[92m✓ OTP Found: {otp_code}\033[0m")
                    else:
                        print(otp_code)
                    return
        except (urllib.error.URLError, TimeoutError, KeyError, RuntimeError):
            pass

        time.sleep(poll_interval)

    print(f"Timed out after {timeout} seconds waiting for OTP.", file=sys.stderr)
    sys.exit(1)


def cmd_wait_link(args: argparse.Namespace, api: TempMailApi) -> None:
    session = load_session()
    inbox_id = args.inbox_id or (session.get("id") if session else None)
    if not inbox_id:
        print("Error: Inbox ID required.", file=sys.stderr)
        sys.exit(1)

    timeout = args.timeout
    deadline = time.time() + timeout
    poll_interval = 2.0
    seen_ids: set[str] = set()

    if sys.stdout.isatty():
        print(f"Waiting up to {timeout}s for incoming verification link email...", file=sys.stderr)

    while time.time() < deadline:
        try:
            messages = api._request("GET", f"/inboxes/{inbox_id}/messages")
            for msg in messages:
                m_id = msg.get("id")
                if not m_id or m_id in seen_ids:
                    continue

                detail = api._request("GET", f"/messages/{m_id}")
                seen_ids.add(m_id)

                search_text = (
                    (detail.get("body_text") or "")
                    + " "
                    + (detail.get("body_html") or "")
                )
                match = _VERIFY_LINK_RE.search(search_text)
                if match:
                    link = match.group(0)
                    if sys.stdout.isatty():
                        print(f"\033[92m✓ Verification Link Found: {link}\033[0m")
                    else:
                        print(link)
                    return
        except (urllib.error.URLError, TimeoutError, KeyError, RuntimeError):
            pass

        time.sleep(poll_interval)

    print(f"Timed out after {timeout} seconds waiting for verification link.", file=sys.stderr)
    sys.exit(1)


def cmd_export(args: argparse.Namespace, api: TempMailApi) -> None:
    eml_text = api._request("GET", f"/messages/{args.message_id}/export")
    out_file = args.output or f"{args.message_id}.eml"
    with open(out_file, "w", encoding="utf-8") as f:
        f.write(eml_text)
    print(f"✓ Exported RFC 822 email to {out_file}")


def cmd_wait_email(args: argparse.Namespace, api: TempMailApi) -> None:
    session = load_session()
    inbox_id = args.inbox_id or (session.get("id") if session else None)
    if not inbox_id:
        print("Error: Inbox ID required (pass --inbox or run `tempmail create` first).", file=sys.stderr)
        sys.exit(1)
    params: dict[str, Any] = {"timeout_seconds": args.timeout}
    if args.subject:
        params["subject"] = args.subject
    if args.tag_prefix:
        params["tag_prefix"] = args.tag_prefix
    if args.otp_only:
        params["otp_only"] = "true"
    msg = api._request("GET", f"/inboxes/{inbox_id}/messages/wait", params=params)
    print(json.dumps(msg, indent=2))


def cmd_inject(args: argparse.Namespace, api: TempMailApi) -> None:
    session = load_session()
    inbox_id = args.inbox_id or (session.get("id") if session else None)
    if not inbox_id:
        print("Error: Inbox ID required.", file=sys.stderr)
        sys.exit(1)
    res = api._request(
        "POST",
        f"/inboxes/{inbox_id}/inject",
        body={
            "sender": args.sender,
            "subject": args.subject,
            "body_text": args.body,
        },
    )
    print(json.dumps(res, indent=2))


def cmd_qa_audit(args: argparse.Namespace, api: TempMailApi) -> None:
    res = api._request("GET", f"/messages/{args.message_id}/qa-audit")
    print(json.dumps(res, indent=2))


def cmd_delete(args: argparse.Namespace, api: TempMailApi) -> None:
    session = load_session()
    inbox_id = args.inbox_id or (session.get("id") if session else None)
    if not inbox_id:
        print("No active inbox to delete.", file=sys.stderr)
        sys.exit(1)

    path = f"/users/me/inboxes/{inbox_id}" if api.api_key else f"/inboxes/{inbox_id}"
    api._request("DELETE", path)
    clear_session()
    print(f"✓ Inbox {inbox_id} disposed and active session cleared.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tempmail",
        description="TempMail CLI: Disposable Email for Developers, QA, and CI/CD pipelines.",
    )
    parser.add_argument("--api-url", default=DEFAULT_API_URL, help="TempMail API base URL")
    parser.add_argument("--api-key", default=None, help="API Key (X-API-Key)")
    parser.add_argument("--token", default=None, help="Inbox Access Token (X-Inbox-Token)")

    sub = parser.add_subparsers(dest="command", help="Available subcommands")

    # create
    p_create = sub.add_parser("create", help="Create a temporary inbox")
    p_create.add_argument("--alias", help="Custom local-part username")
    p_create.add_argument("--domain", help="Custom domain")
    p_create.add_argument("--label", help="Optional label")

    # status
    sub.add_parser("status", help="Show active inbox session")

    # messages
    p_msg = sub.add_parser("messages", help="List received messages")
    p_msg.add_argument("--inbox", dest="inbox_id", help="Inbox UUID (defaults to active session)")
    p_msg.add_argument("--search", help="Search subject or sender")
    p_msg.add_argument("--otp-only", action="store_true", help="Filter OTP messages")

    # read
    p_read = sub.add_parser("read", help="Read a message by ID")
    p_read.add_argument("message_id", help="Message UUID")

    # wait-otp
    p_otp = sub.add_parser("wait-otp", help="Wait for an incoming OTP code and print it")
    p_otp.add_argument("--inbox", dest="inbox_id", help="Inbox UUID (defaults to active session)")
    p_otp.add_argument("--timeout", type=int, default=60, help="Timeout in seconds (default 60)")

    # wait-link
    p_link = sub.add_parser("wait-link", help="Wait for a verification link and print it")
    p_link.add_argument("--inbox", dest="inbox_id", help="Inbox UUID (defaults to active session)")
    p_link.add_argument("--timeout", type=int, default=60, help="Timeout in seconds (default 60)")

    # export
    p_exp = sub.add_parser("export", help="Download raw .eml file")
    p_exp.add_argument("message_id", help="Message UUID")
    p_exp.add_argument("-o", "--output", help="Output file path")

    # delete
    p_del = sub.add_parser("delete", help="Dispose active inbox")
    p_del.add_argument("--inbox", dest="inbox_id", help="Inbox UUID (defaults to active session)")

    # wait-email (Pro CI)
    p_we = sub.add_parser("wait-email", help="Wait for matching email via server-side long-poll (Pro)")
    p_we.add_argument("--inbox", dest="inbox_id", help="Inbox UUID (defaults to active session)")
    p_we.add_argument("--timeout", type=float, default=15.0, help="Wait timeout seconds")
    p_we.add_argument("--subject", help="Subject substring filter")
    p_we.add_argument("--tag-prefix", dest="tag_prefix", help="Alias/tag prefix filter")
    p_we.add_argument("--otp-only", action="store_true", help="Wait for OTP email only")

    # inject (Pro CI)
    p_inj = sub.add_parser("inject", help="Synthetically inject test email into inbound pipeline (Pro)")
    p_inj.add_argument("--inbox", dest="inbox_id", help="Inbox UUID (defaults to active session)")
    p_inj.add_argument("--sender", default="ci@example.com")
    p_inj.add_argument("--subject", required=True)
    p_inj.add_argument("--body", default="Synthetic CI body")

    # qa-audit (Pro QA)
    p_qa = sub.add_parser("qa-audit", help="Run inbound QA audit on a message (Pro)")
    p_qa.add_argument("message_id", help="Message UUID")

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    api = TempMailApi(base_url=args.api_url, api_key=args.api_key, token=args.token)

    cmd_map = {
        "create": cmd_create,
        "status": cmd_status,
        "messages": cmd_messages,
        "read": cmd_read,
        "wait-otp": cmd_wait_otp,
        "wait-link": cmd_wait_link,
        "wait-email": cmd_wait_email,
        "inject": cmd_inject,
        "qa-audit": cmd_qa_audit,
        "export": cmd_export,
        "delete": cmd_delete,
    }

    handler = cmd_map.get(args.command)
    if handler:
        try:
            handler(args, api)
        except Exception as exc:  # noqa: BLE001
            print(f"Error: {exc}", file=sys.stderr)
            sys.exit(1)


if __name__ == "__main__":
    main()
