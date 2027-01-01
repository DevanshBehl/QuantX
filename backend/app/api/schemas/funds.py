"""Schemas for the global index funds endpoint."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.api.schemas.common import Meta
from app.api.schemas.trading import Probabilities


class FundEstimate(BaseModel):
    as_of: date
    probabilities: Probabilities
    status: Literal["OK", "ABSTAIN"]
    abstain_reasons: list[str]


class FundOut(BaseModel):
    symbol: str
    name: str | None
    follows: str
    currency: str | None
    includes_dividends: bool  # false where Yahoo's prices leave them out
    last_date: date
    last_close: float
    change_1d: float | None
    change_1m: float | None
    change_1y: float | None
    estimate: FundEstimate | None


class FundModel(BaseModel):
    """The experimental model's own evidence. Skill is log loss saved against the base rates."""

    version: str
    horizon: int
    is_reliable: bool
    cv_skill: float
    holdout_skill: float
    holdout_ece: float
    holdout_start: date
    holdout_end: date
    holdout_rows: int


class FundsOut(BaseModel):
    meta: Meta
    funds: list[FundOut]
    missing: list[str]  # configured, but no stored bars yet
    model: FundModel | None
    note: str | None  # why there are no estimates


class FundRuleResult(BaseModel):
    rule: Literal["hold", "sma200", "cross"]
    label: str
    final_value: float
    total_return: float
    cagr: float
    volatility: float
    sharpe: float | None
    max_drawdown: float
    trades: int  # buys + sells
    invested: float  # share of sessions with a holding
    costs: float
    # yearly log growth minus buy and hold's, with a 95% interval; null for buy and hold
    gap: float | None
    gap_low: float | None
    gap_high: float | None


class FundBacktestOut(BaseModel):
    """Model-free rules on one fund. Amounts are in the fund's currency; taxes are not included."""

    meta: Meta
    symbol: str
    follows: str
    currency: str | None
    includes_dividends: bool
    start: date
    end: date
    initial_capital: float
    cost_bps: float  # commission + slippage, each way
    rules: list[FundRuleResult]
    dates: list[date]  # the last session of each week
    equity: dict[str, list[float]]  # rule → portfolio value on those dates
