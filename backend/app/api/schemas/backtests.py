"""Schemas for backtests and prediction history (plan §18.2 #11, #18–#21, §18.3)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.api.schemas.common import Meta
from app.api.schemas.trading import Probabilities
from app.data.provider import normalize_symbol


class ThresholdsIn(BaseModel):
    theta_buy: float | None = Field(None, ge=0, le=1)
    theta_sell: float | None = Field(None, ge=0, le=1)
    delta: float | None = Field(None, ge=0, le=1)
    rho_min: float | None = Field(None, ge=-1, le=1)
    sas_veto: float | None = Field(None, ge=0, le=100)


class BacktestRequest(BaseModel):
    name: str | None = Field(None, max_length=200)
    symbols: list[str] = Field(min_length=1, max_length=30)
    start: date
    end: date
    initial_capital: float = Field(100_000, gt=0)
    commission_bps: float = Field(10, ge=0, le=100)
    slippage_bps: float = Field(5, ge=0, le=100)
    risk_per_trade: float = Field(0.01, ge=0.001, le=0.05)
    max_position_pct: float = Field(0.2, ge=0.01, le=1)
    k_sl: float = Field(2.0, gt=0, le=10)
    k_tp: float = Field(3.0, gt=0, le=20)
    allow_short: bool = False
    thresholds: ThresholdsIn = Field(default_factory=ThresholdsIn)
    reliability_gate: bool = True
    walk_forward_run: str | None = None
    benchmark: Literal["buy_and_hold", "SPY"] = "buy_and_hold"

    @field_validator("symbols")
    @classmethod
    def _symbols(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(normalize_symbol(s) for s in v))

    @model_validator(mode="after")
    def _dates(self) -> BacktestRequest:
        if self.start >= self.end:
            raise ValueError("start must be before end")
        if (self.end - self.start).days < 365:
            raise ValueError("a backtest needs at least one year")
        return self


class RunCreated(BaseModel):
    run_id: int
    job_id: int


class BacktestSummary(BaseModel):
    run_id: int
    name: str
    status: Literal["queued", "running", "done", "failed"]
    symbols: list[str]
    start: date
    end: date
    created_at: datetime
    finished_at: datetime | None
    total_return: float | None
    sharpe: float | None
    max_drawdown: float | None
    n_trades: int | None
    benchmark_total_return: float | None
    includes_test_period: bool
    error: str | None


class EquityPoint(BaseModel):
    date: date
    equity: float
    benchmark_equity: float | None
    drawdown: float
    exposure: float


class BacktestResult(BaseModel):
    run_id: int
    name: str
    status: Literal["queued", "running", "done", "failed"]
    config: dict[str, Any]
    metrics: dict[str, Any] | None
    benchmark_metrics: dict[str, Any] | None
    equity_curve: list[EquityPoint]
    includes_test_period: bool
    error: str | None
    meta: Meta


class TradeOut(BaseModel):
    symbol: str
    side: Literal["long", "short"]
    entry_date: date
    entry_price: float
    exit_date: date | None
    exit_price: float | None
    quantity: float
    costs: float
    pnl: float | None
    return_pct: float | None
    exit_reason: Literal["tp", "sl", "time", "signal"] | None  # None: closed at the run's end


class TradesOut(BaseModel):
    run_id: int
    page: int
    page_size: int
    total: int
    trades: list[TradeOut]


class HistoryPoint(BaseModel):
    as_of: date
    probabilities: Probabilities
    predicted_class: Literal["UP", "DOWN", "SIDEWAYS"] | None
    status: Literal["OK", "ABSTAIN"]
    abstain_reasons: list[str]
    fold: int
    is_model_reliable: bool
    realized: Literal["UP", "DOWN", "SIDEWAYS"] | None  # the label, once its horizon has passed


class PredictionHistoryOut(BaseModel):
    symbol: str
    walk_forward_run: str
    points: list[HistoryPoint]
    meta: Meta
