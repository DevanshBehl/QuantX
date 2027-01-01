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
