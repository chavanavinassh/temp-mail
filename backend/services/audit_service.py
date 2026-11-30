"""
Shared Customer & Org Audit Log helper + Team RBAC role verification helper.
Ensures zero email body content or secrets ever touch audit_logs metadata.
"""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models import AuditLog, Inbox, TeamMember, User

ROLE_RANK = {"viewer": 0, "member": 1, "admin": 2, "owner": 3}


async def record_audit_event(
    db: AsyncSession,
    *,
    actor_user_id: uuid.UUID | None,
    action: str,
    resource_type: str | None = None,
    resource_id: str | None = None,
    request: Request | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Append a metadata-only AuditLog record (never containing email body/OTP secrets)."""
    ip_addr = request.client.host if (request and request.client) else None
    db.add(
        AuditLog(
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=ip_addr,
            event_metadata=metadata or {},
        )
    )


async def get_user_accessible_org_ids(
    user_id: uuid.UUID,
    db: AsyncSession,
    *,
    min_role: str = "viewer",
) -> list[uuid.UUID]:
    """
    Return the user's own ID plus any active organization owner IDs where the user
    holds at least `min_role` (`viewer` < `member` < `admin` < `owner`).
    """
    required_rank = ROLE_RANK.get(min_role, 0)
    res = await db.execute(
        select(TeamMember.organization_user_id, TeamMember.role).where(
            TeamMember.member_user_id == user_id,
            TeamMember.status == "active",
        )
    )
    owner_ids: list[uuid.UUID] = [user_id]
    for org_id, role in res.all():
        if ROLE_RANK.get((role or "viewer").lower(), 0) >= required_rank and org_id not in owner_ids:
            owner_ids.append(org_id)
    return owner_ids


async def resolve_inbox_actor_role(
    inbox: Inbox,
    actor: User,
    db: AsyncSession,
) -> str | None:
    """
    Return the role of `actor` on `inbox`:
    - `'owner'` if `inbox.user_id == actor.id`
    - TeamMember role (`'admin' | 'member' | 'viewer'`) if `actor` is an active member
      of `inbox.user_id`'s organization (respecting folder scoping when set)
    - None if `actor` has no access.
    """
    if inbox.user_id is None:
        return None
    if inbox.user_id == actor.id:
        return "owner"

    res = await db.execute(
        select(TeamMember).where(
            TeamMember.organization_user_id == inbox.user_id,
            TeamMember.member_user_id == actor.id,
            TeamMember.status == "active",
        )
    )
    member = res.scalar_one_or_none()
    if not member:
        return None

    role = (member.role or "viewer").lower()
    # Admins always see shared/org inboxes; members/viewers respect folder visibility when set
    if role == "admin":
        return role
    if inbox.folder_id is None and not inbox.is_shared_with_team:
        return None
    if inbox.folder_id is not None:
        from models import FamilyFolder

        folder = await db.get(FamilyFolder, inbox.folder_id)
        if folder:
            if not folder.is_shared:
                return None
            if folder.allowed_member_ids and str(actor.id) not in folder.allowed_member_ids:
                return None
    return role


def require_min_role(role: str | None, min_role: str, detail: str = "Insufficient team RBAC role") -> None:
    """Raise HTTP 403 if the resolved role falls below `min_role`."""
    if role is None or ROLE_RANK.get(role.lower(), -1) < ROLE_RANK.get(min_role, 0):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
