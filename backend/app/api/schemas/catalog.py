"""Response schemas for assets and model versions (plan §18.2–18.3)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel


class AssetOut(BaseModel):
    symbol: str
    name: str | None
    asset_type: Literal["equity", "etf", "crypto", "index"]
    exchange: str | None
    currency: str | None
    first_date: date | None
    last_date: date | None
    bars: int


class ModelVersionOut(BaseModel):
    version: str
    model_type: Literal["logreg", "xgb"]
    calibration_method: Literal["sigmoid", "isotonic", "none"] | None
    horizon: int
    threshold_mode: str
    threshold_k: float | None
    is_active: bool
    is_reliable: bool
    data_snapshot_sha256: str
    created_at: datetime
    metrics: dict[str, dict[str, float]]  # split → metric → value


class ModelDetailOut(ModelVersionOut):
    feature_list: list[str]
    config: dict[str, Any]
    split_ranges: dict[str, Any]
