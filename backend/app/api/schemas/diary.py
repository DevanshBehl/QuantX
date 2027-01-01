"""Schemas for the forecast diary: the content of its `summary.json`."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

from app.api.schemas.common import Meta


class Probabilities(BaseModel):
    down: float
    sideways: float
    up: float


class Outcome(BaseModel):
    date: date
    price: float
    move: float
    inside: bool
    direction: Literal["DOWN", "SIDEWAYS", "UP"] | None


class DiaryForecast(BaseModel):
    symbol: str
    currency: str
    as_of: date
    made_at: datetime
    sessions: int
    close: float
    range_low: float
    range_high: float
    probabilities: Probabilities | None
    outcome: Outcome | None = None


class Day(BaseModel):
    date: date
    saved: int
    missed: int


class Missed(BaseModel):
    symbol: str
    date: date


class RangeScore(BaseModel):
    """`periods`: forecasts that do not overlap in time, the honest sample size."""

    group: str
    sessions: int
    scored: int
    periods: int
    shown: Literal["formula", "simple"]
    inside: float
    inside_simple: float
    volatility_error: float  # QLIKE of the fitted formula; lower is better
    volatility_error_simple: float


class DirectionScore(BaseModel):
    """`_simple`: always forecasting how often each outcome happened up to mid 2022."""

    model: str
    scored: int
    periods: int
    log_loss: float
    log_loss_simple: float
    right: float
    right_simple: float


class CoursePoint(BaseModel):
    date: date
    inside: float


class Notes(BaseModel):
    already: list[str] = []
    late: list[str] = []
    unavailable: list[str] = []
    not_updated: list[str] = []
    problems: list[str] = []


class DiarySummary(BaseModel):
    updated_at: datetime | None = None  # null before the first run
    started_at: datetime | None = None
    runs: int = 0
    intact: bool = True  # every saved forecast still matches its hash
    last_notes: Notes = Notes()
    range_share: float = 0.8
    saved: int = 0
    scored: int = 0
    days: list[Day] = []
    missed: list[Missed] = []
    ranges: list[RangeScore] = []
    direction: list[DirectionScore] = []
    course: list[CoursePoint] = []
    latest: list[DiaryForecast] = []
    recent: list[DiaryForecast] = []
    versions: list[str] = []


class DiaryOut(DiarySummary):
    meta: Meta
