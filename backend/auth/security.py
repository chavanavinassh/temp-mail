"""
Authentication & Security Utilities.

Security Implementation:
- Password Hashing: Argon2id (OWASP recommended) via argon2-cffi.
- Access Tokens: Short-lived JWTs (HS256) signed with APP_SECRET_KEY.
- Refresh Tokens: Cryptographically secure random strings (SHA-256 hashed in user_sessions).
- Never logs password hashes or raw access tokens.
"""
from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from auth.api_key_auth import api_key_header_scheme, authenticate_api_key
from config import get_settings
from database import get_db
from models import User

settings = get_settings()

# Argon2id password hasher
_ph = PasswordHasher(
    time_cost=3,
    memory_cost=65536,  # 64 MB
    parallelism=4,
    hash_len=32,
)

# JWT settings
ACCESS_TOKEN_EXPIRE_MINUTES = 15
REFRESH_TOKEN_EXPIRE_DAYS = 7
JWT_ALGORITHM = "HS256"

security_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Hash password using Argon2id."""
    return _ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify password against an Argon2id hash."""
    try:
        return _ph.verify(password_hash, password)
    except (VerifyMismatchError, Exception):
        return False


def hash_token(token: str) -> str:
    """Generate SHA-256 hash of a raw token."""
    return hashlib.sha256(token.encode()).hexdigest()


def generate_refresh_token() -> str:
    """Generate a cryptographically secure random refresh token."""
    return secrets.token_urlsafe(32)


def create_access_token(
    user_id: uuid.UUID,
    email: str | None,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT access token."""
    now = datetime.now(UTC)
    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    payload: dict[str, Any] = {
        "sub": str(user_id),
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "type": "access",
    }
    return jwt.encode(payload, settings.app_secret_key, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token."""
    try:
        payload = jwt.decode(
            token,
            settings.app_secret_key,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
        if payload.get("type") != "access":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type",
            )
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
        ) from None
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
        ) from None


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security_bearer),
    api_key_header: str | None = Security(api_key_header_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    FastAPI dependency to retrieve the authenticated user.
    Supports:
    1. X-API-Key: tm_live_... header
    2. Authorization: Bearer tm_live_...
    3. Authorization: Bearer <jwt_access_token>
    """
    # 1. Check X-API-Key header
    if api_key_header:
        return await authenticate_api_key(api_key_header, db)

    # 2. Check Authorization Bearer header
    if credentials and credentials.credentials:
        raw_cred = credentials.credentials.strip()
        if raw_cred.startswith("tm_live_"):
            return await authenticate_api_key(raw_cred, db)

        payload = decode_access_token(raw_cred)
        user_id_str = payload.get("sub")
        if not user_id_str:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Malformed token payload",
            )

        try:
            user_uuid = uuid.UUID(user_id_str)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid user ID format in token",
            ) from None

        result = await db.execute(
            select(User)
            .options(selectinload(User.plan))
            .where(User.id == user_uuid, User.is_active == True)  # noqa: E712
        )
        user = result.scalar_one_or_none()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive",
            )

        return user

    # Neither provided
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authorization credentials required (Bearer JWT or X-API-Key)",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_optional_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(security_bearer),
    api_key_header: str | None = Security(api_key_header_scheme),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    """Optional user dependency — returns None if unauthenticated."""
    if not credentials and not api_key_header:
        return None
    try:
        return await get_current_user(
            credentials=credentials,
            api_key_header=api_key_header,
            db=db,
        )
    except HTTPException:
        return None


async def require_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    """FastAPI dependency: requires current user to have is_admin=True."""
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required",
        )
    return current_user

