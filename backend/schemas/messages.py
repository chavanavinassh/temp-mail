"""Message and Attachment domain Pydantic schemas."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AttachmentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    original_filename: str | None
    content_type: str | None
    size_bytes: int
    scan_status: str
    is_quarantined: bool


class MessageSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    from_address: str
    subject: str | None
    received_at: datetime
    is_read: bool
    is_spam: bool
    is_quarantined: bool
    has_attachments: bool
    otp_detected: bool
    otp_code: str | None = None
    otp_service: str | None = None
    otp_expiry_hint: str | None = None
    verification_link_detected: bool
    tracking_pixels_stripped: int = 0
    is_starred: bool = False
    is_pinned: bool = False
    tags: list[str] = []
    spf_status: str | None = "none"
    dkim_status: str | None = "none"
    dmarc_status: str | None = "none"
    auth_signatures_detail: dict = {}
    structured_cards: dict = {}
    is_suspicious_phishing: bool = False
    category: str = "transactional"
    size_bytes: int


class MessageDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    inbox_id: uuid.UUID
    from_address: str
    to_address: str | None = None
    subject: str | None
    body_text: str | None = None
    body_html: str | None = None
    received_at: datetime
    is_read: bool
    is_spam: bool
    is_quarantined: bool
    has_attachments: bool
    otp_detected: bool
    otp_code: str | None = None
    otp_service: str | None = None
    otp_expiry_hint: str | None = None
    verification_link_detected: bool
    tracking_pixels_stripped: int = 0
    is_starred: bool = False
    is_pinned: bool = False
    tags: list[str] = []
    spf_status: str | None = "none"
    dkim_status: str | None = "none"
    dmarc_status: str | None = "none"
    auth_signatures_detail: dict = {}
    structured_cards: dict = {}
    raw_headers: dict = {}
    is_suspicious_phishing: bool = False
    summary: str | None = None
    category: str = "transactional"
    size_bytes: int
    spam_score: float | None = None
    attachments: list[AttachmentSummary] = []


class MessageTagRequest(BaseModel):
    tags: list[str]


class MessageReadStatusRequest(BaseModel):
    is_read: bool


class MessageSummarizeResponse(BaseModel):
    summary: str


class OtpFeedItem(BaseModel):
    id: uuid.UUID
    inbox_id: uuid.UUID
    inbox_address: str
    otp_code: str
    otp_service: str | None = None
    otp_expiry_hint: str | None = None
    received_at: datetime
    subject: str | None = None
    from_address: str | None = None


class OtpFeedResponse(BaseModel):
    otps: list[OtpFeedItem]


class TopSenderStat(BaseModel):
    sender: str
    count: int
    percentage: float


class EmailIntelligenceResponse(BaseModel):
    total_received: int
    otp_ratio_percent: float
    categories: dict[str, int]
    top_senders: list[TopSenderStat]
    tracking_pixels_blocked: int
    quarantined_attachments: int
    clean_attachments: int

