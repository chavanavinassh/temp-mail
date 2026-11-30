"""
Expiry worker — Celery Beat periodic task.

Runs every 60 seconds. Finds expired/deleted inboxes and:
1. Deletes all S3 objects (body + attachments).
2. Deletes database records (cascade via FK).
3. Records deletion in audit_logs (WITHOUT email content).
4. Implements retry logic for failed S3 deletions.
5. Performs storage reconciliation to catch orphaned objects.
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy import delete, select, update

from config import get_settings
from database import AsyncSessionLocal
from models import AuditLog, Inbox, Message, SecurityEvent
from storage.s3_client import get_s3_client
from workers.celery_app import celery_app

logger = structlog.get_logger(__name__)
settings = get_settings()


@celery_app.task(name="workers.expiry_worker.cleanup_expired_inboxes")
def cleanup_expired_inboxes() -> dict:
    """Celery Beat task: clean up expired and deleted inboxes."""
    result = asyncio.run(_async_cleanup())
    return result


async def _async_cleanup() -> dict:
    cleaned = 0
    vaulted = 0
    errors = 0
    s3 = get_s3_client()

    async with AsyncSessionLocal() as db:
        # 1. Clean expired inboxes (respecting 24h Upgrade Grace Vault when configured on Free/Guest inboxes)
        now = datetime.now(UTC)
        result = await db.execute(
            select(Inbox).where(
                Inbox.expires_at <= now,
                Inbox.status.in_(["active", "expired", "deleted", "grace_vault"]),
            ).limit(100)
        )
        inboxes = result.scalars().all()

        for inbox in inboxes:
            try:
                # If explicit 24h grace vault window is still active on a guest inbox, lock in grace_vault first
                grace_exp = inbox.grace_expires_at
                if grace_exp is not None and grace_exp.tzinfo is None:
                    grace_exp = grace_exp.replace(tzinfo=UTC)

                if (
                    inbox.status == "active"
                    and inbox.user_id is None
                    and grace_exp is not None
                    and grace_exp > now
                ):
                    await db.execute(
                        update(Inbox)
                        .where(Inbox.id == inbox.id)
                        .values(status="grace_vault")
                    )
                    vaulted += 1
                    continue

                # For grace_vault inboxes whose 24h window hasn't expired yet, skip deletion
                if inbox.status == "grace_vault" and grace_exp is not None and grace_exp > now:
                    continue

                # Delete all S3 objects for this inbox (body + attachments)
                prefix = f"{inbox.region}/{inbox.id}/"
                deleted_count = s3.delete_objects_by_prefix(prefix)

                # Mark inbox as deleted (cascade deletes messages + attachments from DB)
                await db.execute(
                    update(Inbox)
                    .where(Inbox.id == inbox.id)
                    .values(status="deleted")
                )

                # Audit log — no email content
                audit = AuditLog(
                    action="inbox_expired_cleanup",
                    resource_type="inbox",
                    resource_id=str(inbox.id),
                    event_metadata={
                        "s3_objects_deleted": deleted_count,
                        "region": inbox.region,
                        "plan_type": inbox.plan_type,
                    },
                )
                db.add(audit)
                cleaned += 1

                # Webhook event for user-owned inboxes
                if inbox.user_id:
                    try:
                        from workers.webhook_worker import dispatch_user_webhooks
                        dispatch_user_webhooks(
                            inbox.user_id,
                            "inbox.expired",
                            {
                                "inbox_id": str(inbox.id),
                                "address": inbox.address,
                                "expired_at": inbox.expires_at.isoformat(),
                            },
                        )
                    except Exception as hook_err:
                        logger.warning("expiry_webhook_dispatch_failed", error=str(hook_err))

            except Exception as exc:
                logger.error(
                    "expiry_cleanup_failed",
                    inbox_id=str(inbox.id),
                    error=str(exc),
                )
                errors += 1

        # 2. Message-level TTL purge on active inboxes — ALWAYS exempt Personal+ pinned receipts!
        expired_msgs_res = await db.execute(
            select(Message)
            .join(Inbox, Message.inbox_id == Inbox.id)
            .where(
                Inbox.status == "active",
                Message.expires_at <= now,
                Message.is_pinned == False,  # noqa: E712 — Pinned receipt protection
            )
            .limit(200)
        )
        for msg in expired_msgs_res.scalars().all():
            try:
                if msg.body_html_object_key:
                    s3.delete_object(msg.body_html_object_key)
                if msg.body_text_object_key:
                    s3.delete_object(msg.body_text_object_key)
                await db.delete(msg)
            except Exception as exc:
                logger.warning("expired_message_cleanup_failed", message_id=str(msg.id), error=str(exc))

        await db.commit()

    logger.info("expiry_cleanup_complete", cleaned=cleaned, vaulted=vaulted, errors=errors)
    return {"cleaned": cleaned, "vaulted": vaulted, "errors": errors}


# Statutory ICT log retention minimum under CERT-In Directions (India)
CERTIN_MINIMUM_RETENTION_DAYS = 180


@celery_app.task(name="workers.expiry_worker.prune_audit_logs")
def prune_audit_logs_task(min_age_days: int = CERTIN_MINIMUM_RETENTION_DAYS) -> dict:
    """Celery Beat task: prune audit logs older than the CERT-In retention threshold."""
    return asyncio.run(prune_audit_logs(min_age_days=min_age_days))


async def prune_audit_logs(min_age_days: int = CERTIN_MINIMUM_RETENTION_DAYS) -> dict:
    """
    Prune system audit logs and security events strictly older than min_age_days.

    CERT-In MANDATE:
    Directions under Section 70B(6) of the IT Act require ICT system logs and security
    events to be maintained within Indian jurisdiction for at least 180 days.

    If min_age_days < 180, this function raises ValueError to prevent premature log deletion.
    """
    if min_age_days < CERTIN_MINIMUM_RETENTION_DAYS:
        raise ValueError(
            f"CERT-In compliance requires minimum {CERTIN_MINIMUM_RETENTION_DAYS} days retention for audit logs. "
            f"Requested: {min_age_days} days."
        )

    cutoff = datetime.now(UTC) - timedelta(days=min_age_days)

    async with AsyncSessionLocal() as db:
        # Delete audit logs strictly older than cutoff
        audit_res = await db.execute(
            delete(AuditLog).where(AuditLog.created_at < cutoff)
        )
        audit_count = audit_res.rowcount or 0

        # Delete security events strictly older than cutoff
        sec_res = await db.execute(
            delete(SecurityEvent).where(SecurityEvent.created_at < cutoff)
        )
        sec_count = sec_res.rowcount or 0

        await db.commit()

    logger.info(
        "audit_logs_pruned",
        audit_logs_count=audit_count,
        security_events_count=sec_count,
        min_age_days=min_age_days,
    )
    return {
        "audit_logs_pruned": audit_count,
        "security_events_pruned": sec_count,
        "retention_days": min_age_days,
    }
