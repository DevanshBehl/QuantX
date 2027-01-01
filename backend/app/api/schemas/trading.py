"""Schemas for predictions, signals and risk (plan §18.2 #10, #14–#17, §18.3)."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.api.schemas.common import Meta
from app.data.provider import normalize_symbol


class Probabilities(BaseModel):
    up: float = Field(ge=0, le=1)
    down: float = Field(ge=0, le=1)
    sideways: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def _sum_to_one(self) -> Probabilities:
        if abs(self.up + self.down + self.sideways - 1) > 1e-6:
            raise ValueError("probabilities must sum to 1")
        return self


class PredictionOut(BaseModel):
    symbol: str
    as_of: date
    horizon: int = Field(ge=1, le=20)
    probabilities: Probabilities
    predicted_class: Literal["UP", "DOWN", "SIDEWAYS"] | None
    status: Literal["OK", "ABSTAIN"]
    abstain_reasons: list[str]
    calibration_method: Literal["sigmoid", "isotonic", "none"]
    model_version: str
    is_model_reliable: bool
    in_sample: bool  # True if the model (or its calibrator) was fitted on this date's period
    change_1d: float | None = None  # last day's price change (simple return)
    change_5d: float | None = None
    meta: Meta


class ManipulationRisk(BaseModel):
    score: float | None
    category: Literal["LOW", "MODERATE", "HIGH", "CRITICAL"] | None


class SignalOut(BaseModel):
    symbol: str
    as_of: date
    decision: Literal["BUY", "SELL", "HOLD", "NO_TRADE"]
    probabilities: Probabilities
    prediction_status: Literal["OK", "ABSTAIN"]
    abstain_reasons: list[str]
    expected_return_gross: float | None
    expected_return_net: float | None
    entry_reference_price: float
    stop_loss: float | None
    take_profit: float | None
    risk_reward: float | None
    position_size_pct: float = Field(ge=0, le=1)
    manipulation_risk: ManipulationRisk
    reasons: list[str]
    explanation: str
    thresholds_used: dict[str, float]
    costs_used: dict[str, float]
    model_version: str
    is_model_reliable: bool
    in_sample: bool
    change_1d: float | None = None
    change_5d: float | None = None
    meta: Meta


class SignalsOut(BaseModel):
    meta: Meta
    counts: dict[str, int]
    signals: list[SignalOut]


class RiskOut(BaseModel):
    symbol: str
    currency: str  # of every price and amount, equity included
    as_of: date
    atr: float
    hv_20: float | None
    hv_60: float | None
    entry_ref: float
    stop_loss: float
    take_profit: float
    risk_reward: float
    shares: float
    position_value: float
    position_pct: float
    risk_amount: float
    max_drawdown_hist: float
    note: str
    meta: Meta


class PositionIn(BaseModel):
    symbol: str
    quantity: float = Field(gt=0)
    entry_price: float = Field(gt=0)

    @field_validator("symbol")
    @classmethod
    def _symbol(cls, v: str) -> str:
        return normalize_symbol(v)


class PortfolioIn(BaseModel):
    equity: float = Field(gt=0)
    # of the equity and the results; default: the positions' currency if they share one, else USD
    currency: str | None = Field(None, min_length=3, max_length=3)
    positions: list[PositionIn] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def _unique(self) -> PortfolioIn:
        symbols = [p.symbol for p in self.positions]
        if len(symbols) != len(set(symbols)):
            raise ValueError("each symbol may appear only once")
        return self


class PortfolioOut(BaseModel):
    currency: str  # of the equity and every amount; each position's prices stay in its own
    fx_as_of: date | None  # the oldest exchange rate used; null if nothing was converted
    exposure_by_asset: list[dict[str, Any]]
    gross_exposure: float
    market_value: float
    cash: float
    cash_pct: float
    open_risk: float
    portfolio_vol: float | None
    current_drawdown: float | None
    max_drawdown_1y: float | None
    limit_breaches: list[dict[str, Any]]
    meta: Meta
