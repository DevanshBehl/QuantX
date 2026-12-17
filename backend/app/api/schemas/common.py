"""Shared response schemas: the error envelope and the analytics meta block (plan §18.1)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.constants import DISCLAIMER

DataNature = Literal["historical", "model_estimate", "simulated"]


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorEnvelope(BaseModel):
    error: ErrorBody


class Meta(BaseModel):
    data_as_of: date | None
    model_version: str | None = None
    detector_version: str | None = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    disclaimer: str = DISCLAIMER
    data_nature: DataNature


class HealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    db: Literal["ok", "error"]
    active_model_version: str | None
    data_as_of: date | None
    version: str
