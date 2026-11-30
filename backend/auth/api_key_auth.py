"""
API Key generation, hashing, and authentication utilities.

Security:
- Format: tm_live_<64-hex> (72 chars total).
- Raw API key is shown ONCE upon creation and NEVER stored or logged.
- Only SHA-256 hash is persisted in the database.
- Key prefix (first 12 chars) is stored for user identification in UI.
- Validates user subscription has `api_access == True`.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime

from fastapi import HTTPException, status
from fastapi.security import APIKeyHeader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from models import ApiKey, User

API_KEY_PREFIX = "tm_live_"
api_key_header_scheme = APIKeyHeader(name="X-API-Key", auto_error=False)


def generate_api_key() -> tuple[str, str, str]:
    """
    Generate a new API key.
    Returns: (raw_key, key_prefix, key_hash)
    """
    token_entropy = secrets.token_hex(32)  # 64 hex characters
    raw_key = f"{API_KEY_PREFIX}{token_entropy}"
    key_prefix = raw_key[:12]  # e.g. 'tm_live_a1b2'
    key_hash = hash_api_key(raw_key)
    return raw_key, key_prefix, key_hash


def hash_api_key(raw_key: str) -> str:
    """Compute SHA-256 hash of raw API key."""
    return hashlib.sha256(raw_key.strip().encode("utf-8")).hexdigest()


async def authenticate_api_key(raw_key: str, db: AsyncSession) -> User:
    """
    Authenticate an API key string:
    - Verifies hash matches active key in db
    - Verifies key has not expired
    - Verifies user exists, is active, and their plan allows api_access
    - Updates key last_used_at timestamp
    """
    raw_key = raw_key.strip()
    if not raw_key.startswith(API_KEY_PREFIX):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key format. Must start with 'tm_live_'",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    k_hash = hash_api_key(raw_key)
    now = datetime.now(UTC)

    result = await db.execute(
        select(ApiKey)
        .options(selectinload(ApiKey.user).selectinload(User.plan))
        .where(
            ApiKey.key_hash == k_hash,
            ApiKey.is_active == True,  # noqa: E712
        )
    )
    api_key_obj = result.scalar_one_or_none()

    if not api_key_obj:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    if api_key_obj.expires_at:
        exp = api_key_obj.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=UTC)
        if exp <= now:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="API key has expired",
                headers={"WWW-Authenticate": "ApiKey"},
            )

    user = api_key_obj.user
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account associated with API key is inactive",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    if not user.plan or not user.plan.api_access:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="API access is not enabled on your plan. Upgrade to Pro to use API keys.",
        )

    from rate_limiter import check_api_rate_limit

    limit_per_min = getattr(user.plan, "api_rate_limit_per_min", 300) or 300
    allowed, rate_headers = check_api_rate_limit(f"apikey:{api_key_obj.id}", limit_per_min)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"API key rate limit ({limit_per_min}/min + CI surge grace) exceeded. Retry shortly.",
            headers=rate_headers,
        )

    # Update last_used_at
    api_key_obj.last_used_at = now
    await db.commit()

    return user
