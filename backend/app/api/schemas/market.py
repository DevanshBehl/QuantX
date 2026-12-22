"""Schemas for data, market, analysis, anomaly and job endpoints (plan §18.2–18.3)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.api.schemas.common import Meta
from app.data.provider import normalize_symbol

AssetType = Literal["equity", "etf", "crypto", "index"]
Category = Literal["LOW", "MODERATE", "HIGH", "CRITICAL"]
Pattern = Literal[
    "NONE",
    "PUMP_PHASE_SUSPECTED",
    "PUMP_AND_DUMP_PATTERN",
    "VOLUME_ANOMALY",
    "PRICE_VOLUME_DIVERGENCE",
]


class AssetCreate(BaseModel):
    symbol: str
    asset_type: AssetType | None = None

    @field_validator("symbol")
    @classmethod
    def _symbol(cls, v: str) -> str:
        return normalize_symbol(v)


class IngestRequest(BaseModel):
    symbols: list[str] = Field(min_length=1, max_length=50)
    start: date
    end: date | None = None
    provider: Literal["yfinance", "csv"] = "yfinance"

    @field_validator("symbols")
    @classmethod
    def _symbols(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(normalize_symbol(s) for s in v))

    @model_validator(mode="after")
    def _order(self) -> IngestRequest:
        if self.end is not None and self.start > self.end:
            raise ValueError("start must not be after end")
        return self


class JobCreated(BaseModel):
    job_id: int


class JobOut(BaseModel):
    id: int
    type: str
    status: Literal["queued", "running", "done", "failed"]
    progress: float
    error: str | None
    result_ref: str | None
    payload: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class DataQualityOut(BaseModel):
    symbol: str
    run_at: datetime
    rows_fetched: int
    rows_stored: int
    duplicates: int
    rejected: int
    gaps: int
    first_date: date | None
    last_date: date | None
    snapshot_sha256: str | None
    details: dict[str, Any]


class Bar(BaseModel):
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: float


class OhlcvOut(BaseModel):
    meta: Meta
    symbol: str
    bars: list[Bar]


class IndicatorsOut(BaseModel):
    meta: Meta
    symbol: str
    series: dict[str, list[Any]]  # "date" plus one list per indicator; null during warm-up


class Indicators(BaseModel):
    z_ret: float | None
    z_vol: float | None
    z_range: float | None
    z_ret5: float | None
    vol_ratio: float | None
    if_percentile: float | None
    rules_fired: list[str]
    run_up_pct: float | None = None
    reversal_pct: float | None = None


class Episode(BaseModel):
    start: date
    end: date
    days: int


class LayerScores(BaseModel):
    """Each detector layer's score on [0, 1] before weighting; None if unavailable that day."""

    statistical: float | None
    rules: float | None
    isolation_forest: float | None


class AlertOut(BaseModel):
    symbol: str
    detection_date: date
    score: float = Field(ge=0, le=100)
    category: Category
    pattern_label: Pattern
    indicators: Indicators
    layers: LayerScores | None = None
    explanation: str
    label_source: Literal["synthetic", "documented_case", "unlabeled"]
    detector_version: str
    limitations: str
    episode: Episode | None = None


class ScorePoint(BaseModel):
    date: date
    score: float = Field(ge=0, le=100)
    category: Category


class AnomaliesOut(BaseModel):
    meta: Meta
    layer_weights: LayerScores  # how the layers combine into the SAS
    category_cuts: list[float]  # MODERATE, HIGH, CRITICAL lower bounds
    symbol: str
    scores: list[ScorePoint]
    alerts: list[AlertOut]


class ScanOut(BaseModel):
    meta: Meta
    layer_weights: LayerScores
    category_cuts: list[float]
    min_category: Category
    lookback_days: int
    alerts: list[AlertOut]
