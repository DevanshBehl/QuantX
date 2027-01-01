"""Schemas for the market-index endpoints."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel

from app.api.schemas.common import Meta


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
    dates: list[date]
    series: dict[str, list[float | None]]
