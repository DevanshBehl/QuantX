"""Response schema for GET /overview (plan §18.2 #23)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel

from app.api.schemas.common import Meta
from app.api.schemas.market import AlertOut


class ModelSummary(BaseModel):
    version: str
    model_type: str
    calibration_method: str | None
    horizon: int
    is_reliable: bool
    metrics_split: str | None  # which split the metrics are from ("calib" for calibrated models)
    metrics: dict[str, float]


class LatestBacktest(BaseModel):
    run_id: int
    name: str
    start: date
    end: date
    finished_at: datetime | None
    total_return: float | None
    sharpe: float | None
    max_drawdown: float | None
    n_trades: int | None
    benchmark_total_return: float | None
    includes_test_period: bool


class OverviewOut(BaseModel):
    meta: Meta
    universe_size: int
    data_as_of: date | None
    signal_counts: dict[str, int] | None  # None when there is no active model
    top_alerts: list[AlertOut]
    alert_days: int
    model_summary: ModelSummary | None
    latest_backtest: LatestBacktest | None
    notes: list[str]  # why a part is missing, in plain words
