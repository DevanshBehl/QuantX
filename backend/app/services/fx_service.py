"""Stored exchange rates: download, and conversion between two currencies."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pandas as pd
from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session

from app.core.config import AppConfig
from app.core.exceptions import InsufficientData, InvalidParameter, QuantXError
from app.data import fx
from app.data.provider import MarketDataProvider
from app.database.models import FxRate


@dataclass
class RateResult:
    currency: str
    stored: int = 0
    dropped: int = 0
    first: date | None = None
    last: date | None = None
    error: str | None = None


def ingest_rates(
    session_factory: Callable[[], Session],
    provider: MarketDataProvider,
    currencies: Iterable[str],
    start: date,
    now: datetime | None = None,
) -> list[RateResult]:
    """Download each currency's history from `start` and replace what is stored from that day on.
    A currency that fails keeps its stored rates."""
    # Yahoo's currency days are London days
    today = pd.Timestamp((now or datetime.now(UTC)).astimezone(ZoneInfo("Europe/London")).date())
    out = []
    for currency in currencies:
        try:
            bars = provider.fetch_ohlcv(fx.yahoo_symbol(currency), start)
        except QuantXError as exc:
            out.append(RateResult(currency, error=exc.message))
            continue
        rates, dropped = fx.clean_rates(bars, today)
        if rates.empty:
            out.append(RateResult(currency, error="No usable rates."))
            continue
        rows = [
            {"currency": currency, "date": d.date(), "per_usd": float(v)} for d, v in rates.items()
        ]
        with session_factory() as session, session.begin():
            session.execute(
                delete(FxRate).where(FxRate.currency == currency, FxRate.date >= rows[0]["date"])
            )
            session.execute(insert(FxRate), rows)
        out.append(RateResult(currency, len(rows), dropped, rows[0]["date"], rows[-1]["date"]))
    return out


def latest(session: Session) -> dict[str, tuple[date, float]]:
    """{currency: (date, units per USD)} for every stored currency."""
    newest = (
        select(FxRate.currency, func.max(FxRate.date).label("date"))
        .group_by(FxRate.currency)
        .subquery()
    )
    rows = session.scalars(
        select(FxRate).join(
            newest, (FxRate.currency == newest.c.currency) & (FxRate.date == newest.c.date)
        )
    )
    return {r.currency: (r.date, r.per_usd) for r in rows}


def check_currency(cfg: AppConfig, currency: str) -> str:
    code = currency.strip().upper()
    if code != fx.BASE and code not in cfg.currencies:
        raise InvalidParameter(
            f"Unknown currency {code!r}.", {"currencies": [fx.BASE, *cfg.currencies]}
        )
    return code


def conversion(
    session: Session, source: str, target: str, dates: pd.Series | pd.DatetimeIndex
) -> pd.Series:
    """What one unit of `source` is worth in `target` on each date. Missing where no rate is known;
    an error if the newest date has none."""
    days = pd.DatetimeIndex(dates)
    if source == target:
        return pd.Series(1.0, index=days)
    factor = _per_usd(session, target, days) / _per_usd(session, source, days)
    if len(factor) and pd.isna(factor.iloc[-1]):
        raise InsufficientData(
            f"No recent exchange rate between {source} and {target}. "
            "Run scripts/ingest.py --currencies.",
            {"source": source, "target": target, "date": str(days[-1].date())},
        )
    return factor


def _per_usd(session: Session, currency: str, days: pd.DatetimeIndex) -> pd.Series:
    if currency == fx.BASE:
        return pd.Series(1.0, index=days)
    rows = session.execute(
        select(FxRate.date, FxRate.per_usd).where(FxRate.currency == currency).order_by(FxRate.date)
    ).all()
    rates = pd.Series(
        [r.per_usd for r in rows],
        index=pd.DatetimeIndex([r.date for r in rows], dtype="datetime64[ns]"),
        dtype="float64",
    )
    return fx.as_of(rates, days)
