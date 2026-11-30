"""Common base schemas and mixins."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class TimestampMixin(BaseModel):
    created_at: datetime


class HealthResponse(BaseModel):
    status: str
    region: str
