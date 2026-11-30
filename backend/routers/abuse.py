"""
Abuse reporting router.

Handles user/visitor reports of phishing, malware, spam, or abusive behavior.
Automatically suspends inboxes that receive >= 3 reports within a 1-hour rolling window.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from metrics import ABUSE_REPORTS_TOTAL
from models import AbuseReport, Inbox, SecurityEvent
from rate_limiter import limiter
from schemas import AbuseReportCreate, AbuseReportResponse

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/abuse", tags=["abuse"])

AUTO_SUSPEND_THRESHOLD = 3
AUTO_SUSPEND_WINDOW_HOURS = 1


@router.post(
    "/report",
    response_model=AbuseReportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Report an inbox for abuse, phishing, malware, or spam",
)
@limiter.limit("20/minute")
async def report_abuse(
    request: Request,
    body: AbuseReportCreate,
    db: AsyncSession = Depends(get_db),
) -> AbuseReportResponse:
    """
    Submit an abuse report for an inbox.
    If 3 or more reports are received for the inbox within 1 hour,
    it is automatically suspended to protect platform and users.
    """
    result = await db.execute(select(Inbox).where(Inbox.id == body.inbox_id))
    inbox = result.scalar_one_or_none()
    if not inbox:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inbox not found",
        )

    reporter_ip = request.client.host if request.client else None

    report = AbuseReport(
        reported_inbox_id=body.inbox_id,
        reporter_ip=reporter_ip,
        report_type=body.report_type,
        description=body.description,
        status="open",
        created_at=datetime.now(UTC),
    )
    db.add(report)
    await db.flush()
    ABUSE_REPORTS_TOTAL.labels(report_type=body.report_type).inc()

    # Check 1-hour window report count for this inbox
    window_start = datetime.now(UTC) - timedelta(hours=AUTO_SUSPEND_WINDOW_HOURS)
    cnt_stmt = select(func.count(AbuseReport.id)).where(
        AbuseReport.reported_inbox_id == body.inbox_id,
        AbuseReport.created_at >= window_start,
    )
    recent_count = (await db.execute(cnt_stmt)).scalar() or 0

    if recent_count >= AUTO_SUSPEND_THRESHOLD and inbox.status != "suspended":
        inbox.status = "suspended"
        sec_event = SecurityEvent(
            event_type="inbox_auto_suspended",
            severity="high",
            source_ip=reporter_ip,
            details={
                "inbox_id": str(inbox.id),
                "inbox_address": inbox.address,
                "reports_count": recent_count,
                "reason": f"Exceeded {AUTO_SUSPEND_THRESHOLD} abuse reports within {AUTO_SUSPEND_WINDOW_HOURS} hour(s)",
            },
        )
        db.add(sec_event)
        logger.warning(
            "inbox_auto_suspended_due_to_abuse",
            inbox_id=str(inbox.id),
            count=recent_count,
        )

    await db.commit()
    await db.refresh(report)
    return AbuseReportResponse.model_validate(report)
