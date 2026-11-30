"""
Authentication router: Registration, Login, Session Refresh, and Logout.

Security controls:
- Argon2id password hashing.
- Strong password complexity (>=12 chars, upper, lower, digit).
- Session tracking via SHA-256 hashed refresh tokens in user_sessions.
- Token rotation on refresh.
- Rate limiting on login and register.
- Never logs passwords, tokens, or hashes.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from auth.security import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    REFRESH_TOKEN_EXPIRE_DAYS,
    create_access_token,
    generate_refresh_token,
    get_current_user,
    hash_password,
    hash_token,
    verify_password,
)
from config import get_settings
from database import get_db
from models import Plan, SecurityEvent, User, UserSession
from rate_limiter import limiter
from schemas import (
    AuthSuccessResponse,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
    UserPublic,
)

logger = structlog.get_logger(__name__)
router = APIRouter()
settings = get_settings()


async def _get_or_create_default_plan(db: AsyncSession) -> Plan:
    """Retrieve the default free plan or initialize it if database is empty."""
    result = await db.execute(select(Plan).where(Plan.name == "free"))
    plan = result.scalar_one_or_none()
    if not plan:
        plan = Plan(
            id=uuid.uuid4(),
            name="free",
            display_name="Free Plan",
            max_inboxes=1,
            retention_seconds=settings.retention_free_seconds,
            max_message_size_bytes=10 * 1024 * 1024,
            api_access=False,
            webhook_access=False,
            custom_domain_access=False,
            price_inr_monthly=0,
            is_active=True,
        )
        db.add(plan)
        await db.flush()
    return plan


def _build_auth_response(user: User, raw_refresh_token: str) -> AuthSuccessResponse:
    access_token = create_access_token(
        user_id=user.id,
        email=user.email,
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    user_public = UserPublic(
        id=user.id,
        email=user.email,
        is_verified=user.is_verified,
        plan_type=user.plan.name if user.plan else "free",
        region=user.region,
        created_at=user.created_at,
    )
    return AuthSuccessResponse(
        access_token=access_token,
        refresh_token=raw_refresh_token,
        token_type="bearer",  # nosec B106
        expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=user_public,
    )


# ---------------------------------------------------------------------------
# POST /api/v1/auth/register
# ---------------------------------------------------------------------------


@router.post(
    "/auth/register",
    response_model=AuthSuccessResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
@limiter.limit("5/minute")
async def register(
    request: Request,
    body: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthSuccessResponse:
    # Check if email is already registered
    existing = await db.execute(select(User).where(User.email == body.email.lower().strip()))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists",
        )

    default_plan = await _get_or_create_default_plan(db)
    pwd_hash = hash_password(body.password)

    user = User(
        id=uuid.uuid4(),
        email=body.email.lower().strip(),
        password_hash=pwd_hash,
        is_active=True,
        is_verified=False,
        plan_id=default_plan.id,
        region=settings.region,
    )
    db.add(user)
    await db.flush()
    user.plan = default_plan

    # Create session with hashed refresh token
    raw_refresh = generate_refresh_token()
    session = UserSession(
        id=uuid.uuid4(),
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("User-Agent"),
        expires_at=datetime.now(UTC) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
        revoked=False,
    )
    db.add(session)
    await db.commit()

    logger.info("user_registered", user_id=str(user.id), region=settings.region)
    return _build_auth_response(user, raw_refresh)


# ---------------------------------------------------------------------------
# POST /api/v1/auth/login
# ---------------------------------------------------------------------------


@router.post(
    "/auth/login",
    response_model=AuthSuccessResponse,
    summary="Authenticate and obtain tokens",
)
@limiter.limit("10/minute")
async def login(
    request: Request,
    body: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthSuccessResponse:
    result = await db.execute(
        select(User)
        .options(selectinload(User.plan))
        .where(User.email == body.email.lower().strip())
    )
    user = result.scalar_one_or_none()

    client_ip = request.client.host if request.client else None
    if not user or not user.password_hash or not verify_password(body.password, user.password_hash):
        # Security audit log on failed attempt
        sec_event = SecurityEvent(
            event_type="auth_failure",
            severity="low",
            source_ip=client_ip,
            details={"email": body.email[:50]},
        )
        db.add(sec_event)
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is suspended",
        )

    # Issue new session
    raw_refresh = generate_refresh_token()
    session = UserSession(
        id=uuid.uuid4(),
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        ip_address=client_ip,
        user_agent=request.headers.get("User-Agent"),
        expires_at=datetime.now(UTC) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
        revoked=False,
    )
    db.add(session)
    await db.commit()

    logger.info("user_logged_in", user_id=str(user.id))
    return _build_auth_response(user, raw_refresh)


# ---------------------------------------------------------------------------
# POST /api/v1/auth/refresh
# ---------------------------------------------------------------------------


@router.post(
    "/auth/refresh",
    response_model=AuthSuccessResponse,
    summary="Rotate refresh token and issue new access token",
)
@limiter.limit("20/minute")
async def refresh_tokens(
    request: Request,
    body: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
) -> AuthSuccessResponse:
    hashed = hash_token(body.refresh_token)
    now = datetime.now(UTC)

    result = await db.execute(
        select(UserSession)
        .where(
            UserSession.token_hash == hashed,
            UserSession.revoked == False,  # noqa: E712
            UserSession.expires_at > now,
        )
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    # Revoke old session (token rotation)
    session.revoked = True

    # Retrieve user
    user_res = await db.execute(
        select(User)
        .options(selectinload(User.plan))
        .where(User.id == session.user_id, User.is_active == True)  # noqa: E712
    )
    user = user_res.scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or suspended",
        )

    # Issue new session
    raw_new_refresh = generate_refresh_token()
    new_session = UserSession(
        id=uuid.uuid4(),
        user_id=user.id,
        token_hash=hash_token(raw_new_refresh),
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("User-Agent"),
        expires_at=now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
        revoked=False,
    )
    db.add(new_session)
    await db.commit()

    return _build_auth_response(user, raw_new_refresh)


# ---------------------------------------------------------------------------
# POST /api/v1/auth/logout
# ---------------------------------------------------------------------------


@router.post(
    "/auth/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Log out and revoke session",
)
async def logout(
    current_user: User = Depends(get_current_user),
    body: RefreshTokenRequest | None = None,
    db: AsyncSession = Depends(get_db),
) -> None:
    if body and body.refresh_token:
        hashed = hash_token(body.refresh_token)
        await db.execute(
            update(UserSession)
            .where(UserSession.token_hash == hashed, UserSession.user_id == current_user.id)
            .values(revoked=True)
        )
    else:
        # Revoke all sessions for this user
        await db.execute(
            update(UserSession)
            .where(UserSession.user_id == current_user.id)
            .values(revoked=True)
        )
    await db.commit()
    logger.info("user_logged_out", user_id=str(current_user.id))


# ---------------------------------------------------------------------------
# GET /api/v1/auth/me
# ---------------------------------------------------------------------------


@router.get(
    "/auth/me",
    response_model=UserPublic,
    summary="Get authenticated user details",
)
async def get_me(current_user: User = Depends(get_current_user)) -> UserPublic:
    return UserPublic(
        id=current_user.id,
        email=current_user.email,
        is_verified=current_user.is_verified,
        plan_type=current_user.plan.name if current_user.plan else "free",
        region=current_user.region,
        created_at=current_user.created_at,
    )
