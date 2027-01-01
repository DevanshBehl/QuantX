"""Market indices (^NSEI, ^NDX, …): a performance summary and a rebased comparison.

Prices only. Indices are never modelled, scored or traded (see `market.INDEX_IDS`). Every figure
is in the index's own currency, and most indices exclude dividends, so their returns are not
directly comparable with the dividend-adjusted funds in the universe.
"""

from __future__ import annotations

from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import InsufficientData, InvalidParameter
from app.data.provider import normalize_symbol
from app.database.models import Asset
from app.database.repositories.market import get_asset, load_bars
from app.risk.measures import historical_vol, max_drawdown
from app.services import fx_service

# A look-back close may be this much older than asked for (weekends, long holidays).
MAX_LOOKBACK_GAP = pd.Timedelta(days=14)


def stored_indices(session: Session, order: list[str]) -> list[Asset]:
    """Active indices: the configured ones in config order, then any others by symbol."""
    rows = session.scalars(
        select(Asset).where(Asset.asset_type == "index", Asset.is_active.is_(True))
    )
    rank = {s: i for i, s in enumerate(order)}
    return sorted(rows, key=lambda a: (rank.get(a.symbol, len(rank)), a.symbol))


def closes(session: Session, symbol: str) -> pd.Series:
    bars = load_bars(session, symbol)
    return pd.Series(bars["close"].to_numpy("float64"), index=pd.DatetimeIndex(bars["date"]))


def in_currency(session: Session, symbol: str, close: pd.Series, currency: str) -> pd.Series:
    """Closes converted at each day's rate; days without a known rate are left out."""
    own = get_asset(session, symbol).currency
    if own is None:
        raise InsufficientData(f"The currency of {symbol} is not known.", {"symbol": symbol})
    rate = fx_service.conversion(session, own, currency, pd.DatetimeIndex(close.index))
    return (close * rate.to_numpy()).dropna()


def change_since(close: pd.Series, offset: pd.DateOffset) -> float | None:
    """Simple return since the last close on or before (last date − offset). None if the history
    does not reach back that far."""
    target = close.index[-1] - offset
    past = close.loc[:target]
    if past.empty or target - past.index[-1] > MAX_LOOKBACK_GAP:
        return None
    return float(close.iloc[-1] / past.iloc[-1] - 1)


def summarize(close: pd.Series) -> dict[str, Any]:
    """Latest level, returns, volatility and the last year's range, from daily closes."""
    last = close.index[-1]
    year = close.loc[last - pd.DateOffset(years=1) :]
    vol = historical_vol(close, 20, "index")
    return {
        "last_date": last.date(),
        "last_close": float(close.iloc[-1]),
        "change_1d": float(close.iloc[-1] / close.iloc[-2] - 1) if len(close) > 1 else None,
        "change_1m": change_since(close, pd.DateOffset(months=1)),
        "change_1y": change_since(close, pd.DateOffset(years=1)),
        "change_5y": change_since(close, pd.DateOffset(years=5)),
        "hv_20": vol if pd.notna(vol) else None,
        "high_1y": float(year.max()),
        "low_1y": float(year.min()),
        "from_high_1y": float(close.iloc[-1] / year.max() - 1),
        "max_drawdown_1y": max_drawdown(year),
    }


def index_symbols(session: Session, symbols: list[str]) -> list[str]:
    """Normalized, de-duplicated symbols; 404 if unknown, 4xx if not an index."""
    out = []
    for s in dict.fromkeys(normalize_symbol(s) for s in symbols):
        if get_asset(session, s).asset_type != "index":
            raise InvalidParameter(f"{s} is not a market index.", {"symbol": s})
        out.append(s)
    return out


def rebased(series: dict[str, pd.Series], years: int | None) -> pd.DataFrame:
    """Weekly closes rebased to 100 in the first week every index has one.

    Exchanges keep different holidays, so daily rows would be full of holes. Each week uses the
    index's last close of that week; a week with no session stays missing, never filled. Rows are
    dated by the latest session any of the indices had that week.
    """
    if years is not None:
        start = max(s.index[-1] for s in series.values()) - pd.DateOffset(years=years)
        series = {k: s.loc[start:] for k, s in series.items()}
    weekly, dates = {}, {}
    for symbol, s in series.items():
        week = s.index.to_period("W-SUN")
        weekly[symbol] = s.groupby(week).last()
        dates[symbol] = s.index.to_series().groupby(week).max()
    frame = pd.concat(weekly, axis=1).sort_index()
    frame.index = pd.DatetimeIndex(pd.concat(dates, axis=1).sort_index().max(axis=1))
    complete = frame.notna().all(axis=1)
    if not complete.any():
        raise InsufficientData("These indices have no week in common.", {"symbols": list(series)})
    frame = frame.loc[complete.idxmax() :]
    return frame / frame.iloc[0] * 100
