"""Schemas for the market-index endpoints."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.api.schemas.common import Meta
from app.api.schemas.market import Episode


class IndexSummary(BaseModel):
    """Returns are price changes in the index's own currency; null if the history is too short."""

    symbol: str
    name: str | None
    exchange: str | None
    currency: str | None
    first_date: date
    last_date: date
    last_close: float
    change_1d: float | None
    change_1m: float | None
    change_1y: float | None
    change_5y: float | None
    hv_20: float | None
    high_1y: float
    low_1y: float
    from_high_1y: float
    max_drawdown_1y: float


class IndicesOut(BaseModel):
    meta: Meta
    indices: list[IndexSummary]
    missing: list[str]  # configured, but no stored bars yet


class IndexComparisonOut(BaseModel):
    meta: Meta
    base_date: date  # every index is 100 here
    currency: str | None  # null: each index in its own currency
    dates: list[date]
    series: dict[str, list[float | None]]


class IndexAlert(BaseModel):
    """One unusual move (neighbouring days merged), dated at its most extreme day."""

    symbol: str
    name: str | None
    date: date
    level: Literal["UNUSUAL", "EXTREME"]
    kind: Literal["DAY_FALL", "DAY_RISE", "FIVE_DAY_FALL", "FIVE_DAY_RISE", "WIDE_RANGE"]
    percentile: float  # share of reference days with a less unusual move
    change_1d: float | None
    change_5d: float | None
    range_pct: float | None
    z_ret: float | None
    z_ret5: float | None
    z_range: float | None
    vol_expansion: float | None  # 10-day over 60-day volatility
    episode: Episode
    explanation: str


class IndexAlertsOut(BaseModel):
    meta: Meta
    lookback_days: int
    alerts: list[IndexAlert]
