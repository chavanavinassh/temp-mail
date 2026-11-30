"""
API Keys Router.

Allows authenticated users with eligible plans (api_access == True) to:
- Generate API keys for programmatic platform integration.
- List active API keys with prefix previews.
- Revoke API keys.

Security:
- The raw API key (tm_live_...) is returned ONCE upon creation and NEVER stored or logged.
- Only SHA-256 hashes are persisted.
- Enforces plan entitlements (Pro Developer).
"""
from __future__ import annotations

import uuid

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.api_key_auth import generate_api_key
from auth.security import get_current_user
from database import get_db
from models import ApiKey, User
from schemas import ApiKeyCreate, ApiKeyCreatedResponse, ApiKeyResponse
from services.audit_service import record_audit_event

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/api-keys", tags=["API Keys"])


@router.post(
    "",
    response_model=ApiKeyCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new API key",
)
async def create_api_key(
    request: Request,
    body: ApiKeyCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiKeyCreatedResponse:
    """
    Generate an API key for programmatic access.
    The raw plaintext key is displayed ONCE in this response and is NEVER stored or retrievable again.
    """
    from billing.features import plan_has_feature, plan_limit

    if not current_user.plan or not plan_has_feature(current_user.plan, "rest_api"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="API access is not enabled on your plan. Upgrade to Pro.",
        )

    # Check key count quota (configurable via Admin feature_limits, default Pro = 50, -1 = unlimited)
    max_keys = plan_limit(current_user.plan, "max_api_keys")
    if max_keys == 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"API key quota is 0 for {current_user.plan.display_name}. Increase Max Active API Keys in Admin.",
        )

    if max_keys > 0:
        count_res = await db.execute(
            select(func.count()).where(
                ApiKey.user_id == current_user.id,
                ApiKey.is_active == True,  # noqa: E712
            )
        )
        current_count = count_res.scalar() or 0
        if current_count >= max_keys:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Maximum active API keys ({max_keys}) reached for {current_user.plan.display_name}. Revoke an unused key before creating a new one.",
            )

    raw_key, key_prefix, key_hash = generate_api_key()

    api_key = ApiKey(
        user_id=current_user.id,
        name=body.name.strip(),
        key_hash=key_hash,
        key_prefix=key_prefix,
        is_active=True,
        expires_at=body.expires_at,
    )
    db.add(api_key)
    await db.flush()
    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="api_key.create",
        resource_type="api_key",
        resource_id=str(api_key.id),
        request=request,
        metadata={"key_prefix": key_prefix, "name": api_key.name},
    )
    await db.commit()
    await db.refresh(api_key)

    logger.info("api_key_created", user_id=str(current_user.id), key_prefix=key_prefix)

    return ApiKeyCreatedResponse(
        id=api_key.id,
        name=api_key.name,
        key_prefix=api_key.key_prefix,
        is_active=api_key.is_active,
        last_used_at=api_key.last_used_at,
        expires_at=api_key.expires_at,
        created_at=api_key.created_at,
        raw_key=raw_key,
    )


@router.get(
    "",
    response_model=list[ApiKeyResponse],
    summary="List active API keys",
)
async def list_api_keys(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ApiKeyResponse]:
    """List all API keys owned by the user (raw keys are never returned)."""
    from billing.features import plan_has_feature

    if not current_user.plan or not plan_has_feature(current_user.plan, "rest_api"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="API access is not enabled on your plan. Upgrade to Pro.",
        )

    result = await db.execute(
        select(ApiKey)
        .where(
            ApiKey.user_id == current_user.id,
            ApiKey.is_active == True,  # noqa: E712
        )
        .order_by(ApiKey.created_at.desc())
    )
    keys = result.scalars().all()
    return [ApiKeyResponse.model_validate(k) for k in keys]


@router.delete(
    "/{key_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke an API key",
)
async def revoke_api_key(
    request: Request,
    key_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Revoke and permanently delete an API key."""
    result = await db.execute(
        select(ApiKey).where(
            ApiKey.id == key_id,
            ApiKey.user_id == current_user.id,
        )
    )
    api_key = result.scalar_one_or_none()
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="API key not found",
        )

    await db.delete(api_key)
    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="api_key.revoke",
        resource_type="api_key",
        resource_id=str(key_id),
        request=request,
    )
    await db.commit()
    logger.info("api_key_revoked", user_id=str(current_user.id), key_id=str(key_id))
