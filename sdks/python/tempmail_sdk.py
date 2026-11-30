"""
Official Python SDK for TempMail Pro Developer Platform (zero external dependencies).
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from typing import Any


class TempMailSDKClient:
    """Minimal zero-dependency Python client for Pro Developer CI & QA automation."""

    def __init__(self, api_key: str | None = None, base_url: str | None = None) -> None:
        self.api_key = (api_key or os.environ.get("TEMPMAIL_API_KEY", "")).strip()
        if not self.api_key:
            raise ValueError("TEMPMAIL_API_KEY is required")
        self.base_url = (base_url or os.environ.get("TEMPMAIL_API_URL", "http://localhost:8000/api/v1")).rstrip("/")

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None, params: dict[str, Any] | None = None) -> Any:
        url = f"{self.base_url}{path}"
        if params:
            clean_p = {k: str(v) for k, v in params.items() if v is not None}
            if clean_p:
                url += f"?{urllib.parse.urlencode(clean_p)}"

        raw = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=raw, method=method)
        req.add_header("X-API-Key", self.api_key)
        req.add_header("Accept", "application/json")
        if raw is not None:
            req.add_header("Content-Type", "application/json")

        with urllib.request.urlopen(req, timeout=35) as resp:
            if resp.status == 204:
                return None
            return json.loads(resp.read().decode("utf-8"))

    def create_inbox(self, **kwargs: Any) -> dict[str, Any]:
        return self._request("POST", "/users/me/inboxes", body=kwargs)

    def wait_for_email(
        self,
        inbox_id: str,
        *,
        timeout_seconds: float = 15.0,
        subject: str | None = None,
        sender: str | None = None,
        otp_only: bool = False,
        tag_prefix: str | None = None,
        fields: str | None = None,
    ) -> dict[str, Any]:
        return self._request(
            "GET",
            f"/inboxes/{inbox_id}/messages/wait",
            params={
                "timeout_seconds": timeout_seconds,
                "subject": subject,
                "sender": sender,
                "otp_only": "true" if otp_only else None,
                "tag_prefix": tag_prefix,
                "fields": fields,
            },
        )

    def inject_email(self, inbox_id: str, sender: str, subject: str, body_text: str, body_html: str | None = None) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/inboxes/{inbox_id}/inject",
            body={"sender": sender, "subject": subject, "body_text": body_text, "body_html": body_html},
        )

    def match_message(self, message_id: str, pattern: str, target: str = "all") -> dict[str, Any]:
        return self._request("POST", f"/messages/{message_id}/match", body={"pattern": pattern, "target": target})

    def qa_audit(self, message_id: str) -> dict[str, Any]:
        return self._request("GET", f"/messages/{message_id}/qa-audit")

    def delete_inbox(self, inbox_id: str) -> None:
        self._request("DELETE", f"/users/me/inboxes/{inbox_id}")
