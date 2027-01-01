"""Schemas for the volatility forecast."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.api.schemas.common import Meta


class HorizonForecast(BaseModel):
    sessions: int
    method: Literal["formula", "simple"]  # simple: the formula failed its check for this group
    volatility: float = Field(gt=0)  # annualised
    range_low: float  # price range meant to hold `range_share` of outcomes
    range_high: float


class AssetForecast(BaseModel):
    symbol: str
    name: str | None
    currency: str
    group: str
    as_of: date
    close: float
    usual_volatility: float  # the last 250 sessions, annualised
    horizons: list[HorizonForecast]


class ForecastCheck(BaseModel):
    """How the formula did against the best simple guess on data it had not seen."""

    group: str
    sessions: int
    passed: bool
    improvement: float  # forecast error removed; negative: worse than the simple guess
    range_coverage: float  # of the method that is shown


class VolatilityOut(BaseModel):
    forecasts: list[AssetForecast]
    checks: list[ForecastCheck]
    checked_from: date
    checked_to: date
    range_share: float
    meta: Meta
