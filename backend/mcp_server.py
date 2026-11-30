"""
Official Model Context Protocol (MCP) Server for TempMail.

Allows AI developer agents (Claude Desktop, Cursor, Antigravity, Windsurf, CI bots)
to natively create disposable inboxes, receive emails, poll for OTPs, and extract
verification links during automated integration and end-to-end testing.

Protocol:
- Model Context Protocol (MCP) JSON-RPC 2.0 over standard input / output (stdio).
- Spec version: 2024-11-05.

Usage:
    python -m backend.mcp_server
    python backend/mcp_server.py --api-url http://localhost:8000/api/v1
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sys
import time
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# Default configuration from environment
DEFAULT_API_URL = os.environ.get("TEMPMAIL_API_URL", "http://localhost:8000/api/v1").rstrip("/")
DEFAULT_API_KEY = os.environ.get("TEMPMAIL_API_KEY", "")

_OTP_RE = re.compile(r"\b\d{4,8}\b")
_VERIFY_LINK_RE = re.compile(
    r"https?://[^\s\"'<>]+(?:verify|confirm|activate|token|code)[^\s\"'<>]*",
    re.IGNORECASE,
)


class TempMailClient:
    """HTTP client communicating with the TempMail REST API."""

    def __init__(self, base_url: str = DEFAULT_API_URL, api_key: str = DEFAULT_API_KEY):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        headers = {"User-Agent": "TempMail-MCP-Server/1.0"}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        self.client = httpx.Client(base_url=self.base_url, headers=headers, timeout=15.0)

    def close(self):
        self.client.close()

    def _headers_for_token(self, token: str | None = None) -> dict[str, str]:
        headers = {}
        if token:
            headers["X-Inbox-Token"] = token
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def create_inbox(
        self,
        custom_alias: str | None = None,
        custom_label: str | None = None,
        domain: str | None = None,
    ) -> dict[str, Any]:
        """Create a disposable inbox."""
        payload: dict[str, Any] = {}
        if custom_alias:
            payload["custom_alias"] = custom_alias
        if custom_label:
            payload["custom_label"] = custom_label
        if domain:
            payload["domain"] = domain

        # If API key is present, use private user inbox endpoint; otherwise public
        if self.api_key:
            resp = self.client.post("/users/me/inboxes", json=payload)
        else:
            resp = self.client.post("/inboxes", json=payload)

        resp.raise_for_status()
        return resp.json()

    def list_messages(
        self,
        inbox_id: str,
        token: str | None = None,
        search: str | None = None,
        otp_only: bool = False,
    ) -> list[dict[str, Any]]:
        """List incoming messages for an inbox."""
        params: dict[str, Any] = {}
        if search:
            params["search"] = search
        if otp_only:
            params["otp_only"] = "true"

        resp = self.client.get(
            f"/inboxes/{inbox_id}/messages",
            params=params,
            headers=self._headers_for_token(token),
        )
        resp.raise_for_status()
        return resp.json()

    def get_message(self, message_id: str, token: str | None = None) -> dict[str, Any]:
        """Get full message details by ID."""
        resp = self.client.get(
            f"/messages/{message_id}",
            headers=self._headers_for_token(token),
        )
        resp.raise_for_status()
        return resp.json()

    def export_eml(self, message_id: str, token: str | None = None) -> str:
        """Download raw RFC 822 .eml content."""
        resp = self.client.get(
            f"/messages/{message_id}/export",
            headers=self._headers_for_token(token),
        )
        resp.raise_for_status()
        return resp.text

    def delete_inbox(self, inbox_id: str, token: str | None = None) -> dict[str, Any]:
        """Delete / dispose an inbox."""
        if self.api_key:
            resp = self.client.delete(f"/users/me/inboxes/{inbox_id}")
        else:
            resp = self.client.delete(
                f"/inboxes/{inbox_id}",
                headers=self._headers_for_token(token),
            )
        resp.raise_for_status()
        return {"status": "deleted", "inbox_id": inbox_id}

    def wait_for_otp(
        self,
        inbox_id: str,
        token: str | None = None,
        timeout_seconds: int = 60,
        poll_interval: float = 2.0,
    ) -> dict[str, Any]:
        """
        Polls the inbox until a message arrives with an OTP code.
        Extracts and returns the 4-8 digit code.
        """
        deadline = time.time() + timeout_seconds
        seen_message_ids: set[str] = set()

        while time.time() < deadline:
            try:
                messages = self.list_messages(inbox_id=inbox_id, token=token)
                for msg in messages:
                    msg_id = msg.get("id")
                    if not msg_id or msg_id in seen_message_ids:
                        continue

                    # If marked as otp_detected or inspect message body
                    detail = self.get_message(msg_id, token=token)
                    seen_message_ids.add(msg_id)

                    text_to_search = (detail.get("subject") or "") + " " + (
                        detail.get("body_text") or ""
                    ) + " " + (detail.get("body_html") or "")

                    match = _OTP_RE.search(text_to_search)
                    if match:
                        return {
                            "otp": match.group(0),
                            "message_id": msg_id,
                            "subject": detail.get("subject"),
                            "from_address": detail.get("from_address"),
                            "received_at": detail.get("received_at"),
                        }
            except Exception as exc:
                logger.debug("otp_poll_attempt_failed: %s", exc)

            time.sleep(poll_interval)

        raise TimeoutError(f"Timed out after {timeout_seconds}s waiting for OTP email in inbox {inbox_id}")

    def wait_for_verification_link(
        self,
        inbox_id: str,
        token: str | None = None,
        timeout_seconds: int = 60,
        poll_interval: float = 2.0,
    ) -> dict[str, Any]:
        """
        Polls the inbox until a message arrives with an activation / verification link.
        Extracts and returns the URL.
        """
        deadline = time.time() + timeout_seconds
        seen_message_ids: set[str] = set()

        while time.time() < deadline:
            try:
                messages = self.list_messages(inbox_id=inbox_id, token=token)
                for msg in messages:
                    msg_id = msg.get("id")
                    if not msg_id or msg_id in seen_message_ids:
                        continue

                    detail = self.get_message(msg_id, token=token)
                    seen_message_ids.add(msg_id)

                    text_to_search = (
                        (detail.get("body_text") or "")
                        + " "
                        + (detail.get("body_html") or "")
                    )

                    match = _VERIFY_LINK_RE.search(text_to_search)
                    if match:
                        return {
                            "verification_link": match.group(0),
                            "message_id": msg_id,
                            "subject": detail.get("subject"),
                            "from_address": detail.get("from_address"),
                            "received_at": detail.get("received_at"),
                        }
            except Exception as exc:
                logger.debug("verification_link_poll_failed: %s", exc)

            time.sleep(poll_interval)

        raise TimeoutError(
            f"Timed out after {timeout_seconds}s waiting for verification link in inbox {inbox_id}"
        )

    def wait_for_email(
        self,
        inbox_id: str,
        token: str | None = None,
        timeout_seconds: float = 15.0,
        subject: str | None = None,
        sender: str | None = None,
        otp_only: bool = False,
        tag_prefix: str | None = None,
        fields: str | None = None,
    ) -> dict[str, Any]:
        """Call server-side Pro CI long-poll waitForEmail endpoint."""
        params: dict[str, Any] = {"timeout_seconds": timeout_seconds}
        if subject:
            params["subject"] = subject
        if sender:
            params["sender"] = sender
        if otp_only:
            params["otp_only"] = "true"
        if tag_prefix:
            params["tag_prefix"] = tag_prefix
        if fields:
            params["fields"] = fields
        resp = self.client.get(
            f"/inboxes/{inbox_id}/messages/wait",
            params=params,
            headers=self._headers_for_token(token),
        )
        resp.raise_for_status()
        return resp.json()

    def match_content(
        self,
        message_id: str,
        pattern: str,
        target: str = "all",
        ignore_case: bool = True,
        token: str | None = None,
    ) -> dict[str, Any]:
        """Run server-side regex body matcher (decodes HTML entities like &#x3D;)."""
        resp = self.client.post(
            f"/messages/{message_id}/match",
            json={"pattern": pattern, "target": target, "ignore_case": ignore_case},
            headers=self._headers_for_token(token),
        )
        resp.raise_for_status()
        return resp.json()

    def extract_schema(
        self,
        message_id: str,
        fields_spec: dict[str, Any] | None = None,
        schema_id: str | None = None,
        token: str | None = None,
    ) -> dict[str, Any]:
        """Extract structured JSON fields from a received email."""
        payload: dict[str, Any] = {}
        if schema_id:
            payload["schema_id"] = schema_id
        if fields_spec:
            payload["fields_spec"] = fields_spec
        resp = self.client.post(
            f"/messages/{message_id}/extract",
            json=payload,
            headers=self._headers_for_token(token),
        )
        resp.raise_for_status()
        return resp.json()

    def audit_email(self, message_id: str, token: str | None = None) -> dict[str, Any]:
        """Run inbound HTML/CSS compatibility, ADA/EAA accessibility, header, and link QA audit."""
        resp = self.client.get(
            f"/messages/{message_id}/qa-audit",
            headers=self._headers_for_token(token),
        )
        resp.raise_for_status()
        return resp.json()

    def inject_message(
        self,
        inbox_id: str,
        sender: str = "ci@example.com",
        subject: str = "CI Test Message",
        body_text: str | None = None,
        body_html: str | None = None,
        token: str | None = None,
    ) -> dict[str, Any]:
        """Inject a deterministic synthetic inbound test email into the receive-only pipeline."""
        resp = self.client.post(
            f"/inboxes/{inbox_id}/inject",
            json={
                "sender": sender,
                "subject": subject,
                "body_text": body_text,
                "body_html": body_html,
            },
            headers=self._headers_for_token(token),
        )
        resp.raise_for_status()
        return resp.json()


# Available MCP Tools Specifications
TOOL_DEFINITIONS = [
    {
        "name": "create_inbox",
        "description": "Create a new disposable temporary email inbox. Returns the address, inbox_id, access_token, and expiry.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "custom_alias": {
                    "type": "string",
                    "description": "Optional custom local-part username (e.g. 'my-test-agent').",
                },
                "custom_label": {
                    "type": "string",
                    "description": "Optional label or tag for identifying this test inbox.",
                },
                "domain": {
                    "type": "string",
                    "description": "Optional custom domain name to provision on.",
                },
            },
        },
    },
    {
        "name": "list_messages",
        "description": "List all received emails for a given inbox ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": {
                    "type": "string",
                    "description": "The UUID of the inbox.",
                },
                "token": {
                    "type": "string",
                    "description": "Access token for public inboxes (received from create_inbox).",
                },
                "search": {
                    "type": "string",
                    "description": "Optional keyword to filter messages by subject or sender.",
                },
                "otp_only": {
                    "type": "boolean",
                    "description": "Filter only emails detected as containing OTPs.",
                },
            },
            "required": ["inbox_id"],
        },
    },
    {
        "name": "get_message",
        "description": "Fetch the full content of an email message including body text, sanitized HTML, spam score, and tracking pixel count.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_id": {
                    "type": "string",
                    "description": "The UUID of the message.",
                },
                "token": {
                    "type": "string",
                    "description": "Access token for the inbox.",
                },
            },
            "required": ["message_id"],
        },
    },
    {
        "name": "wait_for_otp",
        "description": "Automated testing helper: Polls the inbox until an incoming email with an OTP code arrives, then regex-extracts and returns the 4-8 digit code.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": {
                    "type": "string",
                    "description": "The UUID of the inbox to monitor.",
                },
                "token": {
                    "type": "string",
                    "description": "Access token for public inbox.",
                },
                "timeout_seconds": {
                    "type": "integer",
                    "description": "Maximum seconds to wait before timing out (default 60).",
                    "default": 60,
                },
            },
            "required": ["inbox_id"],
        },
    },
    {
        "name": "wait_for_verification_link",
        "description": "Automated testing helper: Polls the inbox until an email with an activation or confirmation URL arrives, then extracts and returns the link.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": {
                    "type": "string",
                    "description": "The UUID of the inbox to monitor.",
                },
                "token": {
                    "type": "string",
                    "description": "Access token for public inbox.",
                },
                "timeout_seconds": {
                    "type": "integer",
                    "description": "Maximum seconds to wait before timing out (default 60).",
                    "default": 60,
                },
            },
            "required": ["inbox_id"],
        },
    },
    {
        "name": "export_eml",
        "description": "Export the raw RFC 822 email (.eml MIME text) for a message.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_id": {
                    "type": "string",
                    "description": "The UUID of the message to export.",
                },
                "token": {
                    "type": "string",
                    "description": "Access token for public inbox.",
                },
            },
            "required": ["message_id"],
        },
    },
    {
        "name": "delete_inbox",
        "description": "Immediately dispose and delete a temporary inbox.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": {
                    "type": "string",
                    "description": "The UUID of the inbox to delete.",
                },
                "token": {
                    "type": "string",
                    "description": "Access token for public inbox.",
                },
            },
            "required": ["inbox_id"],
        },
    },
    {
        "name": "wait_for_email",
        "description": "Long-poll until a matching inbound email arrives (supports tag_prefix, subject, sender, otp_only, fields projection).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": {"type": "string"},
                "timeout_seconds": {"type": "number", "default": 15.0},
                "subject": {"type": "string"},
                "sender": {"type": "string"},
                "otp_only": {"type": "boolean", "default": False},
                "tag_prefix": {"type": "string"},
                "fields": {"type": "string"},
                "token": {"type": "string"},
            },
            "required": ["inbox_id"],
        },
    },
    {
        "name": "match_content",
        "description": "Run server-side regex body matching (decodes HTML entities like &#x3D;) on a received message.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_id": {"type": "string"},
                "pattern": {"type": "string"},
                "target": {"type": "string", "enum": ["all", "subject", "text", "html"], "default": "all"},
                "ignore_case": {"type": "boolean", "default": True},
                "token": {"type": "string"},
            },
            "required": ["message_id", "pattern"],
        },
    },
    {
        "name": "extract_schema",
        "description": "Extract structured JSON fields from a received email via a saved or inline schema spec.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_id": {"type": "string"},
                "schema_id": {"type": "string"},
                "fields_spec": {"type": "object"},
                "token": {"type": "string"},
            },
            "required": ["message_id"],
        },
    },
    {
        "name": "audit_email",
        "description": "Run HTML/CSS compatibility, ADA/EAA accessibility, header, and safe verification-link QA audit on a received email.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_id": {"type": "string"},
                "token": {"type": "string"},
            },
            "required": ["message_id"],
        },
    },
    {
        "name": "inject_message",
        "description": "Synthetically inject a deterministic test email straight into the receive-only inbound pipeline for CI testing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "inbox_id": {"type": "string"},
                "sender": {"type": "string"},
                "subject": {"type": "string"},
                "body_text": {"type": "string"},
                "body_html": {"type": "string"},
                "token": {"type": "string"},
            },
            "required": ["inbox_id", "subject"],
        },
    },
]


class McpServer:
    """Stdio Model Context Protocol (MCP) server dispatcher."""

    def __init__(self, client: TempMailClient):
        self.client = client

    def handle_request(self, req: dict[str, Any]) -> dict[str, Any] | None:
        """Process incoming JSON-RPC 2.0 request."""
        req_id = req.get("id")
        method = req.get("method")
        params = req.get("params", {})

        # Handle notifications (no id)
        if req_id is None:
            if method == "notifications/initialized":
                return None
            return None

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {
                        "name": "tempmail-mcp-server",
                        "version": "1.0.0",
                    },
                },
            }

        elif method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}

        elif method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": TOOL_DEFINITIONS},
            }

        elif method == "tools/call":
            tool_name = params.get("name")
            args = params.get("arguments", {})

            try:
                result_data = self._dispatch_tool(tool_name, args)
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [
                            {
                                "type": "text",
                                "text": (
                                    json.dumps(result_data, indent=2)
                                    if isinstance(result_data, (dict, list))
                                    else str(result_data)
                                ),
                            }
                        ],
                        "isError": False,
                    },
                }
            except Exception as exc:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": f"Error: {exc}"}],
                        "isError": True,
                    },
                }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method '{method}' not found"},
        }

    def _dispatch_tool(self, name: str, args: dict[str, Any]) -> Any:
        if name == "create_inbox":
            return self.client.create_inbox(
                custom_alias=args.get("custom_alias"),
                custom_label=args.get("custom_label"),
                domain=args.get("domain"),
            )
        elif name == "list_messages":
            return self.client.list_messages(
                inbox_id=args["inbox_id"],
                token=args.get("token"),
                search=args.get("search"),
                otp_only=args.get("otp_only", False),
            )
        elif name == "get_message":
            return self.client.get_message(
                message_id=args["message_id"],
                token=args.get("token"),
            )
        elif name == "wait_for_otp":
            return self.client.wait_for_otp(
                inbox_id=args["inbox_id"],
                token=args.get("token"),
                timeout_seconds=args.get("timeout_seconds", 60),
            )
        elif name == "wait_for_verification_link":
            return self.client.wait_for_verification_link(
                inbox_id=args["inbox_id"],
                token=args.get("token"),
                timeout_seconds=args.get("timeout_seconds", 60),
            )
        elif name == "export_eml":
            return self.client.export_eml(
                message_id=args["message_id"],
                token=args.get("token"),
            )
        elif name == "delete_inbox":
            return self.client.delete_inbox(
                inbox_id=args["inbox_id"],
                token=args.get("token"),
            )
        elif name == "wait_for_email":
            return self.client.wait_for_email(
                inbox_id=args["inbox_id"],
                token=args.get("token"),
                timeout_seconds=args.get("timeout_seconds", 15.0),
                subject=args.get("subject"),
                sender=args.get("sender"),
                otp_only=args.get("otp_only", False),
                tag_prefix=args.get("tag_prefix"),
                fields=args.get("fields"),
            )
        elif name == "match_content":
            return self.client.match_content(
                message_id=args["message_id"],
                pattern=args["pattern"],
                target=args.get("target", "all"),
                ignore_case=args.get("ignore_case", True),
                token=args.get("token"),
            )
        elif name == "extract_schema":
            return self.client.extract_schema(
                message_id=args["message_id"],
                fields_spec=args.get("fields_spec"),
                schema_id=args.get("schema_id"),
                token=args.get("token"),
            )
        elif name == "audit_email":
            return self.client.audit_email(
                message_id=args["message_id"],
                token=args.get("token"),
            )
        elif name == "inject_message":
            return self.client.inject_message(
                inbox_id=args["inbox_id"],
                sender=args.get("sender", "ci@example.com"),
                subject=args["subject"],
                body_text=args.get("body_text"),
                body_html=args.get("body_html"),
                token=args.get("token"),
            )
        else:
            raise ValueError(f"Unknown tool: {name}")

    def run_stdio(self):
        """Standard MCP loop listening on stdin and responding on stdout."""
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
                resp = self.handle_request(req)
                if resp is not None:
                    sys.stdout.write(json.dumps(resp) + "\n")
                    sys.stdout.flush()
            except json.JSONDecodeError:
                err_resp = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": "Parse error"},
                }
                sys.stdout.write(json.dumps(err_resp) + "\n")
                sys.stdout.flush()


def main():
    parser = argparse.ArgumentParser(description="TempMail Native MCP Server")
    parser.add_argument("--api-url", default=DEFAULT_API_URL, help="TempMail API base URL")
    parser.add_argument("--api-key", default=DEFAULT_API_KEY, help="Optional API key")
    args = parser.parse_args()

    client = TempMailClient(base_url=args.api_url, api_key=args.api_key)
    server = McpServer(client)
    try:
        server.run_stdio()
    finally:
        client.close()


if __name__ == "__main__":
    main()
