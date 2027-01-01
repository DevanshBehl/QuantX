"""Schemas for the currencies endpoint."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class CurrencyOut(BaseModel):
    code: str
    per_usd: float
    as_of: date | None  # null for the US dollar itself


class CurrenciesOut(BaseModel):
    currencies: list[CurrencyOut]
    missing: list[str]  # configured, but no stored rates yet
