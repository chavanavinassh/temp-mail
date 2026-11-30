"""Abuse reporting domain Pydantic schemas."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AbuseReportCreate(BaseModel):
    inbox_id: uuid.UUID
    report_type: str = Field(..., max_length=50)  # e.g., phishing, malware, spam, abusive
    description: str | None = Field(None, max_length=2000)


class AbuseReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reported_inbox_id: uuid.UUID | None
    report_type: str
    status: str
    created_at: datetime
