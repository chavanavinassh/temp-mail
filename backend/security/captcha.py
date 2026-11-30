"""
Cloudflare Turnstile CAPTCHA verification module.
"""
from __future__ import annotations

import httpx
import structlog

from config import get_settings

logger = structlog.get_logger(__name__)

TURNSTILE_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


async def verify_turnstile_token(
    token: str | None,
    remote_ip: str | None = None,
    timeout: float = 5.0,
) -> bool:
    """
    Verify Cloudflare Turnstile token.
    If turnstile_secret_key is empty (e.g. dev/test mode), bypasses verification and returns True.
    If secret is configured, validates token against Cloudflare API.
    """
    settings = get_settings()
    if not settings.turnstile_secret_key:
        return True

    if not token:
        logger.warning("turnstile_token_missing")
        return False

    payload = {
        "secret": settings.turnstile_secret_key,
        "response": token,
    }
    if remote_ip:
        payload["remoteip"] = remote_ip

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(TURNSTILE_VERIFY_URL, data=payload)
            if resp.status_code != 200:
                logger.warning("turnstile_http_status_error", status_code=resp.status_code)
                return False
            data = resp.json()
            success = bool(data.get("success", False))
            if not success:
                logger.warning("turnstile_verification_failed", errors=data.get("error-codes"))
            return success
    except Exception as exc:
        logger.error("turnstile_verification_error", error=str(exc))
        return False
