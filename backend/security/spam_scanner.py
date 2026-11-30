"""
Rspamd Spam Scanner module.

Communicates with the Rspamd HTTP API (/checkv2).
"""
from __future__ import annotations

from typing import Any

import httpx
import structlog

from config import get_settings

logger = structlog.get_logger(__name__)


def _process_rspamd_result(data: dict[str, Any], settings: Any) -> dict[str, Any]:
    score = float(data.get("score", 0.0))
    action = str(data.get("action", "no action"))
    symbols = data.get("symbols", {})

    is_rejected = score >= settings.spam_reject_score or action == "reject"
    is_spam = score >= settings.spam_flag_score or is_rejected

    symbol_names = list(symbols.keys()) if isinstance(symbols, dict) else []

    return {
        "score": score,
        "is_spam": is_spam,
        "is_rejected": is_rejected,
        "action": action,
        "symbols": symbol_names,
    }


def scan_email(
    raw_bytes: bytes,
    sender: str = "",
    recipient: str = "",
    rspamd_url: str | None = None,
    timeout: float = 10.0,
) -> dict[str, Any]:
    """
    Synchronously scan raw email bytes using Rspamd /checkv2 endpoint.

    Returns:
        dict: {"score": float, "is_spam": bool, "is_rejected": bool, "action": str, "symbols": list[str]}
    """
    settings = get_settings()
    if not settings.rspamd_enabled and rspamd_url is None:
        return {
            "score": 0.0,
            "is_spam": False,
            "is_rejected": False,
            "action": "no action",
            "symbols": [],
        }

    base_url = rspamd_url or settings.rspamd_url
    url = f"{base_url.rstrip('/')}/checkv2"
    headers = {
        "Content-Type": "message/rfc822",
    }
    if sender:
        headers["From"] = sender
    if recipient:
        headers["Rcpt"] = recipient

    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, content=raw_bytes, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            return _process_rspamd_result(data, settings)
    except (httpx.RequestError, httpx.HTTPStatusError) as exc:
        logger.warning("rspamd_scan_failed", error=str(exc), url=url)
        return {
            "score": 0.0,
            "is_spam": False,
            "is_rejected": False,
            "action": "no action",
            "symbols": [],
        }


async def async_scan_email(
    raw_bytes: bytes,
    sender: str = "",
    recipient: str = "",
    rspamd_url: str | None = None,
    timeout: float = 10.0,
) -> dict[str, Any]:
    """
    Asynchronously scan raw email bytes using Rspamd /checkv2 endpoint.

    Returns:
        dict: {"score": float, "is_spam": bool, "is_rejected": bool, "action": str, "symbols": list[str]}
    """
    settings = get_settings()
    if not settings.rspamd_enabled and rspamd_url is None:
        return {
            "score": 0.0,
            "is_spam": False,
            "is_rejected": False,
            "action": "no action",
            "symbols": [],
        }

    base_url = rspamd_url or settings.rspamd_url
    url = f"{base_url.rstrip('/')}/checkv2"
    headers = {
        "Content-Type": "message/rfc822",
    }
    if sender:
        headers["From"] = sender
    if recipient:
        headers["Rcpt"] = recipient

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, content=raw_bytes, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            return _process_rspamd_result(data, settings)
    except (httpx.RequestError, httpx.HTTPStatusError) as exc:
        logger.warning("rspamd_async_scan_failed", error=str(exc), url=url)
        return {
            "score": 0.0,
            "is_spam": False,
            "is_rejected": False,
            "action": "no action",
            "symbols": [],
        }
