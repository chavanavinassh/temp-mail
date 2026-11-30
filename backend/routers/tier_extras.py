"""
Tiered Roadmap Features Router (`Personal`, `Plus Family`, and `Pro Developer`).
All endpoints preserve 100% receive-only, zero-outbound-SMTP architecture.
"""
from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.security import get_current_user
from billing.features import plan_has_feature
from config import get_settings
from database import get_db
from models import (
    AliasMerchantLedger,
    Attachment,
    ChatBridge,
    ExtractionSchema,
    FamilyFolder,
    Inbox,
    InboundRule,
    Message,
    QaPortal,
    SmsOtpEntry,
    SmsWebhookBridge,
    SupportTicket,
    User,
)
from security.email_intelligence import extract_otp_details
from security.encryption import encrypt_secret
from services.audit_service import get_user_accessible_org_ids, record_audit_event

logger = structlog.get_logger(__name__)
router = APIRouter()
settings = get_settings()


def _sha256(val: str) -> str:
    return hashlib.sha256(val.encode("utf-8")).hexdigest()


def _require_feature(user: User, feature_key: str, detail: str) -> str:
    if not user.plan or not plan_has_feature(user.plan, feature_key):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
    return (user.plan.name or "free").lower()


# ---------------------------------------------------------------------------
# Personal+ : Site-to-Alias ("Where Used") Ledger & Inbound Rules Lite
# ---------------------------------------------------------------------------


class LedgerMuteUpdate(BaseModel):
    is_muted: bool


class InboundRuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    match_field: str = Field(default="from", pattern="^(from|subject|to)$")
    match_value: str = Field(..., min_length=1, max_length=255)
    action: str = Field(default="auto_tag", pattern="^(auto_tag|mute_push|auto_drop)$")
    action_tag: str | None = Field(default=None, max_length=30)


@router.get("/users/me/where-used", summary="List Site-to-Alias merchant ledger (Personal+)")
async def list_where_used(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    _require_feature(current_user, "where_used_ledger", "Site-to-Alias directory is not enabled for this plan.")
    res = await db.execute(
        select(AliasMerchantLedger)
        .where(AliasMerchantLedger.user_id == current_user.id)
        .order_by(AliasMerchantLedger.last_seen_at.desc())
        .limit(200)
    )
    return [
        {
            "id": str(row.id),
            "inbox_id": str(row.inbox_id),
            "alias_address": row.alias_address,
            "sender_domain": row.sender_domain,
            "service_name": row.service_name,
            "message_count": row.message_count,
            "is_muted": row.is_muted,
            "first_seen_at": row.first_seen_at.isoformat() if row.first_seen_at else None,
            "last_seen_at": row.last_seen_at.isoformat() if row.last_seen_at else None,
        }
        for row in res.scalars().all()
    ]


@router.patch("/users/me/where-used/{entry_id}", summary="Mute or unmute merchant alerts (Personal+)")
async def update_where_used_entry(
    entry_id: uuid.UUID,
    body: LedgerMuteUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    _require_feature(current_user, "where_used_ledger", "Site-to-Alias directory is not enabled for this plan.")
    entry = await db.get(AliasMerchantLedger, entry_id)
    if not entry or entry.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ledger entry not found")
    entry.is_muted = body.is_muted
    await db.commit()
    return {"id": str(entry.id), "is_muted": entry.is_muted}


@router.get("/users/me/rules", summary="List Personal Inbound Rules Lite (Personal+)")
async def list_inbound_rules(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    _require_feature(current_user, "inbound_rules_lite", "Inbound triage rules are not enabled for this plan.")
    res = await db.execute(
        select(InboundRule)
        .where(InboundRule.user_id == current_user.id)
        .order_by(InboundRule.created_at.desc())
    )
    return [
        {
            "id": str(r.id),
            "name": r.name,
            "match_field": r.match_field,
            "match_value": r.match_value,
            "action": r.action,
            "action_tag": r.action_tag,
            "is_active": r.is_active,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in res.scalars().all()
    ]


@router.post("/users/me/rules", status_code=status.HTTP_201_CREATED, summary="Create an Inbound Rule Lite (Personal+)")
async def create_inbound_rule(
    request: Request,
    body: InboundRuleCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    _require_feature(current_user, "inbound_rules_lite", "Inbound triage rules are not enabled for this plan.")
    from billing.features import plan_limit

    max_rules = plan_limit(current_user.plan, "max_inbound_rules")
    if max_rules >= 0:
        existing_rules = (
            await db.execute(select(func.count(InboundRule.id)).where(InboundRule.user_id == current_user.id))
        ).scalar() or 0
        if existing_rules >= max_rules:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Inbound rules limit ({max_rules}) reached for your plan.",
            )
    rule = InboundRule(
        user_id=current_user.id,
        name=body.name.strip(),
        match_field=body.match_field,
        match_value=body.match_value.strip(),
        action=body.action,
        action_tag=body.action_tag.strip()[:30] if body.action_tag else None,
        is_active=True,
    )
    db.add(rule)
    await db.flush()
    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="inbound_rule.create",
        resource_type="inbound_rule",
        resource_id=str(rule.id),
        request=request,
        metadata={"action": rule.action},
    )
    await db.commit()
    await db.refresh(rule)
    return {
        "id": str(rule.id),
        "name": rule.name,
        "match_field": rule.match_field,
        "match_value": rule.match_value,
        "action": rule.action,
        "action_tag": rule.action_tag,
        "is_active": rule.is_active,
    }


@router.delete("/users/me/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete an Inbound Rule (Personal+)")
async def delete_inbound_rule(
    rule_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    rule = await db.get(InboundRule, rule_id)
    if not rule or rule.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inbound rule not found")
    await db.delete(rule)
    await db.commit()


# ---------------------------------------------------------------------------
# Plus Family+ : Household Cards, Folders, Chat Bridges, Digest, Attachment Search, BYO SMS
# ---------------------------------------------------------------------------


class FamilyFolderCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    icon: str = Field(default="📁", max_length=16)
    is_shared: bool = True
    allowed_member_ids: list[str] = Field(default_factory=list)


class ChatBridgeCreate(BaseModel):
    provider: str = Field(..., pattern="^(telegram|discord|slack)$")
    label: str = Field(..., min_length=1, max_length=100)
    webhook_url: str = Field(..., min_length=10, max_length=2048)
    redact_sensitive: bool = True
    otp_only: bool = False
    folder_id: uuid.UUID | None = None


class SmsBridgeCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)


class InboundSmsPayload(BaseModel):
    sender: str = Field(default="SMS-Gateway", max_length=100)
    body: str = Field(..., min_length=1, max_length=2000)


@router.get("/users/me/household-cards", summary="Structured receipts, parcel tracking & free-trial alerts (Plus+)")
async def get_household_cards(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    _require_feature(current_user, "household_cards", "Household receipt and trial cards are not enabled for this plan.")
    owner_ids = await get_user_accessible_org_ids(current_user.id, db)
    inbox_res = await db.execute(select(Inbox.id, Inbox.address).where(Inbox.user_id.in_(owner_ids)))
    inbox_map = {row.id: row.address for row in inbox_res.all()}
    if not inbox_map:
        return {"receipts": [], "packages": [], "subscription_trials": []}

    msg_res = await db.execute(
        select(Message)
        .where(Message.inbox_id.in_(list(inbox_map.keys())), Message.is_quarantined == False)  # noqa: E712
        .order_by(Message.received_at.desc())
        .limit(100)
    )
    receipts, packages, trials = [], [], []
    for m in msg_res.scalars().all():
        cards = m.structured_cards or {}
        base = {
            "message_id": str(m.id),
            "inbox_address": inbox_map.get(m.inbox_id, ""),
            "subject": m.subject,
            "received_at": m.received_at.isoformat(),
        }
        if "receipt" in cards:
            receipts.append({**base, **cards["receipt"]})
        if "package" in cards:
            packages.append({**base, **cards["package"]})
        if "subscription_trial" in cards:
            trials.append({**base, **cards["subscription_trial"]})
    return {"receipts": receipts, "packages": packages, "subscription_trials": trials}


@router.get("/users/me/folders", summary="List shared household/team folders (Plus+)")
async def list_family_folders(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    _require_feature(current_user, "shared_folders", "Shared family folders are not enabled for this plan.")
    owner_ids = await get_user_accessible_org_ids(current_user.id, db)
    res = await db.execute(
        select(FamilyFolder)
        .where(FamilyFolder.owner_user_id.in_(owner_ids))
        .order_by(FamilyFolder.created_at.desc())
    )
    folders = []
    for f in res.scalars().all():
        if f.owner_user_id != current_user.id:
            if not f.is_shared:
                continue
            if f.allowed_member_ids and str(current_user.id) not in f.allowed_member_ids:
                continue
        folders.append({
            "id": str(f.id),
            "owner_user_id": str(f.owner_user_id),
            "name": f.name,
            "icon": f.icon,
            "is_shared": f.is_shared,
            "allowed_member_ids": f.allowed_member_ids or [],
            "created_at": f.created_at.isoformat() if f.created_at else None,
        })
    return folders


@router.post("/users/me/folders", status_code=status.HTTP_201_CREATED, summary="Create a shared family folder (Plus+)")
async def create_family_folder(
    body: FamilyFolderCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    _require_feature(current_user, "shared_folders", "Shared family folders are not enabled for this plan.")
    from billing.features import plan_limit

    max_folders = plan_limit(current_user.plan, "max_shared_folders")
    if max_folders >= 0:
        existing_folders = (
            await db.execute(select(func.count(FamilyFolder.id)).where(FamilyFolder.owner_user_id == current_user.id))
        ).scalar() or 0
        if existing_folders >= max_folders:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Shared folder limit ({max_folders}) reached for your plan.",
            )
    folder = FamilyFolder(
        owner_user_id=current_user.id,
        name=body.name.strip(),
        icon=body.icon.strip() or "📁",
        is_shared=body.is_shared,
        allowed_member_ids=body.allowed_member_ids,
    )
    db.add(folder)
    await db.commit()
    await db.refresh(folder)
    return {
        "id": str(folder.id),
        "name": folder.name,
        "icon": folder.icon,
        "is_shared": folder.is_shared,
        "allowed_member_ids": folder.allowed_member_ids,
    }


@router.delete("/users/me/folders/{folder_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a family folder (Plus+)")
async def delete_family_folder(
    folder_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    folder = await db.get(FamilyFolder, folder_id)
    if not folder or folder.owner_user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Folder not found")
    await db.delete(folder)
    await db.commit()


@router.get("/users/me/chat-bridges", summary="List one-way chat alert bridges (Plus+)")
async def list_chat_bridges(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    _require_feature(current_user, "chat_bridges", "Family chat alert bridges are not enabled for this plan.")
    res = await db.execute(
        select(ChatBridge).where(ChatBridge.user_id == current_user.id).order_by(ChatBridge.created_at.desc())
    )
    return [
        {
            "id": str(b.id),
            "provider": b.provider,
            "label": b.label,
            "redact_sensitive": b.redact_sensitive,
            "otp_only": b.otp_only,
            "folder_id": str(b.folder_id) if b.folder_id else None,
            "is_active": b.is_active,
        }
        for b in res.scalars().all()
    ]


@router.post("/users/me/chat-bridges", status_code=status.HTTP_201_CREATED, summary="Create one-way Telegram/Discord/Slack chat bridge (Plus+)")
async def create_chat_bridge(
    body: ChatBridgeCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    _require_feature(current_user, "chat_bridges", "Family chat alert bridges are not enabled for this plan.")
    from billing.features import plan_limit

    max_bridges = plan_limit(current_user.plan, "max_chat_bridges")
    if max_bridges >= 0:
        existing_bridges = (
            await db.execute(select(func.count(ChatBridge.id)).where(ChatBridge.user_id == current_user.id))
        ).scalar() or 0
        if existing_bridges >= max_bridges:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Chat bridge limit ({max_bridges}) reached for your plan.",
            )
    if not body.webhook_url.startswith(("https://", "http://")):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Bridge webhook URL must use https:// or http://")
    bridge = ChatBridge(
        user_id=current_user.id,
        provider=body.provider,
        label=body.label.strip(),
        webhook_url_encrypted=encrypt_secret(body.webhook_url.strip()),
        redact_sensitive=body.redact_sensitive,
        otp_only=body.otp_only,
        folder_id=body.folder_id,
    )
    db.add(bridge)
    await db.commit()
    await db.refresh(bridge)
    return {
        "id": str(bridge.id),
        "provider": bridge.provider,
        "label": bridge.label,
        "redact_sensitive": bridge.redact_sensitive,
        "otp_only": bridge.otp_only,
        "is_active": bridge.is_active,
    }


@router.delete("/users/me/chat-bridges/{bridge_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a chat alert bridge (Plus+)")
async def delete_chat_bridge(
    bridge_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    bridge = await db.get(ChatBridge, bridge_id)
    if not bridge or bridge.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat bridge not found")
    await db.delete(bridge)
    await db.commit()


@router.get("/users/me/newsletter-digest", summary="Calm Newsletter Digest with tracker scorecards (Plus+)")
async def get_newsletter_digest(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    _require_feature(current_user, "newsletter_digest", "Calm Newsletter Digest is not enabled for this plan.")
    owner_ids = await get_user_accessible_org_ids(current_user.id, db)
    inbox_res = await db.execute(select(Inbox.id).where(Inbox.user_id.in_(owner_ids)))
    inbox_ids = [r[0] for r in inbox_res.all()]
    if not inbox_ids:
        return {"total_newsletters": 0, "total_trackers_blocked": 0, "senders": []}

    msg_res = await db.execute(
        select(Message)
        .where(
            Message.inbox_id.in_(inbox_ids),
            Message.category == "promotional",
            Message.is_quarantined == False,  # noqa: E712
        )
        .order_by(Message.received_at.desc())
        .limit(100)
    )
    groups: dict[str, dict[str, Any]] = {}
    total_pixels = 0
    total_msgs = 0
    for m in msg_res.scalars().all():
        total_msgs += 1
        pixels = int(m.tracking_pixels_stripped or 0)
        total_pixels += pixels
        sender_dom = (m.from_address or "unknown").split("@")[-1].lower()
        bucket = groups.setdefault(sender_dom, {"sender_domain": sender_dom, "count": 0, "trackers_blocked": 0, "latest_subjects": []})
        bucket["count"] += 1
        bucket["trackers_blocked"] += pixels
        if m.subject and len(bucket["latest_subjects"]) < 3:
            bucket["latest_subjects"].append(m.subject)

    return {
        "total_newsletters": total_msgs,
        "total_trackers_blocked": total_pixels,
        "senders": sorted(groups.values(), key=lambda x: x["count"], reverse=True),
    }


@router.get("/users/me/search-attachments", summary="Full-text search across extracted attachment text & filenames (Plus+)")
async def search_attachments_text(
    q: str = Query(..., min_length=1, max_length=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    _require_feature(current_user, "attachment_text_index", "Searchable attachment text index is not enabled for this plan.")
    owner_ids = await get_user_accessible_org_ids(current_user.id, db)
    term = f"%{q.strip()}%"
    res = await db.execute(
        select(Attachment, Message.subject, Message.inbox_id)
        .join(Message, Attachment.message_id == Message.id)
        .join(Inbox, Message.inbox_id == Inbox.id)
        .where(
            Inbox.user_id.in_(owner_ids),
            Attachment.is_quarantined == False,  # noqa: E712
            or_(
                Attachment.extracted_text.ilike(term),
                Attachment.original_filename.ilike(term),
            ),
        )
        .order_by(Attachment.created_at.desc())
        .limit(50)
    )
    return [
        {
            "attachment_id": str(att.id),
            "message_id": str(att.message_id),
            "inbox_id": str(inbox_id),
            "filename": att.original_filename,
            "content_type": att.content_type,
            "message_subject": subject,
            "snippet": (att.extracted_text or "")[:240],
        }
        for att, subject, inbox_id in res.all()
    ]


@router.get("/users/me/sms-bridges", summary="List BYO SMS-Webhook Bridges (Plus+)")
async def list_sms_bridges(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    _require_feature(current_user, "sms_otp_bridge", "BYO SMS-Webhook Bridge is not enabled for this plan.")
    res = await db.execute(
        select(SmsWebhookBridge).where(SmsWebhookBridge.user_id == current_user.id).order_by(SmsWebhookBridge.created_at.desc())
    )
    return [
        {
            "id": str(b.id),
            "name": b.name,
            "bridge_prefix": b.bridge_prefix,
            "is_active": b.is_active,
            "created_at": b.created_at.isoformat() if b.created_at else None,
        }
        for b in res.scalars().all()
    ]


@router.post("/users/me/sms-bridges", status_code=status.HTTP_201_CREATED, summary="Create BYO SMS-Webhook Bridge (Plus+)")
async def create_sms_bridge(
    body: SmsBridgeCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    _require_feature(current_user, "sms_otp_bridge", "BYO SMS-Webhook Bridge is not enabled for this plan.")
    raw_token = f"sms_{secrets.token_urlsafe(24)}"
    bridge = SmsWebhookBridge(
        user_id=current_user.id,
        name=body.name.strip(),
        bridge_token_hash=_sha256(raw_token),
        bridge_prefix=raw_token[:12],
        is_active=True,
    )
    db.add(bridge)
    await db.commit()
    await db.refresh(bridge)
    return {
        "id": str(bridge.id),
        "name": bridge.name,
        "bridge_prefix": bridge.bridge_prefix,
        "ingest_token": raw_token,
        "ingest_path": f"/api/v1/inbound/sms/{raw_token}",
    }


@router.delete("/users/me/sms-bridges/{bridge_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete BYO SMS bridge (Plus+)")
async def delete_sms_bridge(
    bridge_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    bridge = await db.get(SmsWebhookBridge, bridge_id)
    if not bridge or bridge.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="SMS bridge not found")
    await db.delete(bridge)
    await db.commit()


@router.post("/inbound/sms/{bridge_token}", status_code=status.HTTP_201_CREATED, summary="Ingest user-forwarded SMS OTP into Shared Vault")
async def ingest_sms_webhook(
    bridge_token: str,
    payload: InboundSmsPayload,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    tok_hash = _sha256(bridge_token.strip())
    res = await db.execute(
        select(SmsWebhookBridge).where(
            SmsWebhookBridge.bridge_token_hash == tok_hash,
            SmsWebhookBridge.is_active == True,  # noqa: E712
        )
    )
    bridge = res.scalar_one_or_none()
    if not bridge:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid or inactive SMS bridge token")

    detected, code, svc, _ = extract_otp_details(payload.body, from_str=payload.sender, subject="SMS")
    entry = SmsOtpEntry(
        user_id=bridge.user_id,
        bridge_id=bridge.id,
        sender=payload.sender[:100],
        body_preview=payload.body[:255],
        otp_code=code if detected else None,
        otp_service=svc or payload.sender[:40],
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return {
        "id": str(entry.id),
        "otp_detected": detected,
        "otp_code": entry.otp_code,
        "otp_service": entry.otp_service,
    }


# ---------------------------------------------------------------------------
# Pro Developer : JSON Extraction Schemas, QA Guest Portals, Support Desk, Staging Sink
# ---------------------------------------------------------------------------


class ExtractionSchemaCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    fields_spec: dict[str, Any] = Field(..., min_length=1)


class QaPortalCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    inbox_ids: list[uuid.UUID] = Field(..., min_length=1, max_length=25)
    expires_in_days: int = Field(default=14, ge=1, le=90)
    passcode: str | None = Field(default=None, max_length=64)


class SupportTicketCreate(BaseModel):
    topic: str = Field(..., min_length=2, max_length=150)
    message: str = Field(..., min_length=5, max_length=4000)


@router.get("/users/me/extractors", summary="List saved JSON extraction schemas (Pro Developer)")
async def list_extraction_schemas(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    _require_feature(current_user, "json_extractors", "JSON Schema extractors are not enabled for this plan.")
    res = await db.execute(
        select(ExtractionSchema).where(ExtractionSchema.user_id == current_user.id).order_by(ExtractionSchema.created_at.desc())
    )
    return [
        {"id": str(s.id), "name": s.name, "description": s.description, "fields_spec": s.fields_spec}
        for s in res.scalars().all()
    ]


@router.post("/users/me/extractors", status_code=status.HTTP_201_CREATED, summary="Create a reusable JSON extraction schema (Pro Developer)")
async def create_extraction_schema(
    body: ExtractionSchemaCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    _require_feature(current_user, "json_extractors", "JSON Schema extractors are not enabled for this plan.")
    schema_obj = ExtractionSchema(
        user_id=current_user.id,
        name=body.name.strip(),
        description=body.description,
        fields_spec=body.fields_spec,
    )
    db.add(schema_obj)
    await db.commit()
    await db.refresh(schema_obj)
    return {"id": str(schema_obj.id), "name": schema_obj.name, "fields_spec": schema_obj.fields_spec}


@router.delete("/users/me/extractors/{schema_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete an extraction schema (Pro Developer)")
async def delete_extraction_schema(
    schema_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    schema_obj = await db.get(ExtractionSchema, schema_id)
    if not schema_obj or schema_obj.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Extraction schema not found")
    await db.delete(schema_obj)
    await db.commit()


@router.get("/users/me/qa-portals", summary="List branded multi-inbox QA guest portals (Pro Developer)")
async def list_qa_portals(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    _require_feature(current_user, "qa_portals", "Branded multi-inbox QA Portals are not enabled for this plan.")
    res = await db.execute(
        select(QaPortal).where(QaPortal.user_id == current_user.id).order_by(QaPortal.created_at.desc())
    )
    return [
        {
            "id": str(p.id),
            "title": p.title,
            "inbox_ids": p.inbox_ids,
            "expires_at": p.expires_at.isoformat(),
            "is_password_protected": bool(p.passcode_hash),
            "is_active": p.is_active,
        }
        for p in res.scalars().all()
    ]


@router.post("/users/me/qa-portals", status_code=status.HTTP_201_CREATED, summary="Create a branded multi-inbox QA guest portal (Pro Developer)")
async def create_qa_portal(
    body: QaPortalCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    _require_feature(current_user, "qa_portals", "Branded multi-inbox QA Portals are not enabled for this plan.")
    ib_res = await db.execute(
        select(Inbox.id).where(Inbox.user_id == current_user.id, Inbox.id.in_(body.inbox_ids))
    )
    owned_ids = [str(r[0]) for r in ib_res.all()]
    if not owned_ids:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No valid owned inboxes selected for QA portal")

    raw_token = f"qap_{secrets.token_urlsafe(24)}"
    passcode_clean = body.passcode.strip() if (body.passcode and body.passcode.strip()) else None
    portal = QaPortal(
        user_id=current_user.id,
        title=body.title.strip(),
        portal_token_hash=_sha256(raw_token),
        passcode_hash=_sha256(passcode_clean) if passcode_clean else None,
        inbox_ids=owned_ids,
        expires_at=datetime.now(UTC) + timedelta(days=body.expires_in_days),
        is_active=True,
    )
    db.add(portal)
    await db.commit()
    await db.refresh(portal)
    return {
        "id": str(portal.id),
        "title": portal.title,
        "portal_token": raw_token,
        "portal_url": f"/#qa-portal={raw_token}",
        "inbox_ids": portal.inbox_ids,
        "expires_at": portal.expires_at.isoformat(),
        "is_password_protected": bool(passcode_clean),
    }


@router.get("/qa-portals/{portal_token}", summary="Public read-only multi-inbox QA Guest Portal")
async def get_public_qa_portal(
    request: Request,
    portal_token: str,
    passcode: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    tok_hash = _sha256(portal_token.strip())
    now = datetime.now(UTC)
    res = await db.execute(
        select(QaPortal).where(
            QaPortal.portal_token_hash == tok_hash,
            QaPortal.is_active == True,  # noqa: E712
            QaPortal.expires_at > now,
        )
    )
    portal = res.scalar_one_or_none()
    if not portal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="QA Portal not found or expired")

    if portal.passcode_hash:
        supplied = (request.headers.get("X-Portal-Passcode") or passcode or "").strip()
        if not supplied:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Passcode required for this QA portal")
        if _sha256(supplied) != portal.passcode_hash:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid QA portal passcode")

    inbox_uuids = [uuid.UUID(i) for i in (portal.inbox_ids or [])]
    ib_res = await db.execute(select(Inbox).where(Inbox.id.in_(inbox_uuids), Inbox.status == "active"))
    inboxes = ib_res.scalars().all()
    msg_res = await db.execute(
        select(Message)
        .where(Message.inbox_id.in_([ib.id for ib in inboxes]), Message.is_quarantined == False)  # noqa: E712
        .order_by(Message.received_at.desc())
        .limit(100)
    )
    return {
        "title": portal.title,
        "is_read_only": True,
        "inboxes": [{"id": str(ib.id), "address": ib.address, "custom_label": ib.custom_label} for ib in inboxes],
        "messages": [
            {
                "id": str(m.id),
                "inbox_id": str(m.inbox_id),
                "from_address": m.from_address,
                "subject": m.subject,
                "otp_code": m.otp_code,
                "received_at": m.received_at.isoformat(),
            }
            for m in msg_res.scalars().all()
        ],
    }


@router.get("/users/me/support-tickets", summary="List user's support & VIP SLA tickets")
async def list_support_tickets(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    res = await db.execute(
        select(SupportTicket).where(SupportTicket.user_id == current_user.id).order_by(SupportTicket.created_at.desc())
    )
    return [
        {
            "id": str(t.id),
            "topic": t.topic,
            "message": t.message,
            "priority": t.priority,
            "status": t.status,
            "sla_target_hours": t.sla_target_hours,
            "created_at": t.created_at.isoformat(),
        }
        for t in res.scalars().all()
    ]


@router.post("/users/me/support-tickets", status_code=status.HTTP_201_CREATED, summary="Create a tracked support / VIP SLA ticket")
async def create_support_ticket(
    body: SupportTicketCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    plan_name = (current_user.plan.name if current_user.plan else "free").lower()
    if plan_name == "pro" or (current_user.plan and current_user.plan.priority_support):
        priority, sla_hours = "vip_1h", 1
    elif plan_has_feature(current_user.plan, "priority_support"):
        priority, sla_hours = "priority_24h", 24
    else:
        priority, sla_hours = "standard", 48

    ticket = SupportTicket(
        user_id=current_user.id,
        topic=body.topic.strip(),
        message=body.message.strip(),
        priority=priority,
        status="open",
        sla_target_hours=sla_hours,
    )
    db.add(ticket)
    await db.commit()
    await db.refresh(ticket)
    return {
        "id": str(ticket.id),
        "topic": ticket.topic,
        "priority": ticket.priority,
        "status": ticket.status,
        "sla_target_hours": ticket.sla_target_hours,
        "created_at": ticket.created_at.isoformat(),
    }


@router.get("/users/me/staging-sink", summary="Get Isolated Inbound Staging SMTP Capture Sink settings (Pro Developer)")
async def get_staging_sink_info(
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _require_feature(current_user, "staging_sink", "Isolated Staging SMTP Capture Sink is not enabled for this plan.")
    return {
        "enabled": True,
        "receive_only": True,
        "zero_outbound_relay": True,
        "smtp_host": settings.staging_smtp_host,
        "smtp_port": settings.staging_smtp_port,
        "mode": "local_sandbox_sink",
        "example_usage": f"SMTP_HOST={settings.staging_smtp_host} SMTP_PORT={settings.staging_smtp_port}",
    }
