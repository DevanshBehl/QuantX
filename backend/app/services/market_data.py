"""Read-side helpers shared by the market, analysis and anomaly endpoints."""

from __future__ import annotations

from datetime import date

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import InsufficientData, InvalidDateRange
from app.data.provider import normalize_symbol
from app.database.models import Asset, OhlcvBar
from app.database.repositories.market import IN_POOL, OUTSIDE_IDS, get_asset, load_bars
from app.features.market_features import segment_ids


def check_range(start: date | None, end: date | None) -> None:
    if start is not None and end is not None and start > end:
        raise InvalidDateRange(
            "start must not be after end.", {"start": start.isoformat(), "end": end.isoformat()}
        )


def asset_bars(session: Session, symbol: str) -> tuple[Asset, pd.DataFrame]:
    """A known asset (404 otherwise) and all of its stored bars."""
    asset = get_asset(session, normalize_symbol(symbol))
    return asset, load_bars(session, asset.symbol)


def all_bars(session: Session) -> dict[str, pd.DataFrame]:
    """Every active asset's bars, keyed by symbol. Assets without bars are left out, and so are
    indices and global listings: this is what the models and the detector are fitted on."""
    out = {}
    for symbol in session.scalars(
        select(Asset.symbol).where(Asset.is_active.is_(True), IN_POOL).order_by(Asset.symbol)
    ):
        bars = load_bars(session, symbol)
        if len(bars):
            out[symbol] = bars
    return out


def fingerprint(session: Session) -> tuple[int, date | None, object]:
    """Changes whenever the pool's stored bars change (indices and global listings do not
    count): used to invalidate cached computations."""
    row = session.execute(
        select(func.count(), func.max(OhlcvBar.date), func.max(OhlcvBar.ingested_at)).where(
            OhlcvBar.asset_id.not_in(OUTSIDE_IDS)
        )
    ).one()
    return int(row[0]), row[1], row[2]


def in_range(frame: pd.DataFrame, start: date | None, end: date | None) -> pd.DataFrame:
    d = pd.to_datetime(frame["date"])
    keep = pd.Series(True, index=frame.index)
    if start is not None:
        keep &= d >= pd.Timestamp(start)
    if end is not None:
        keep &= d <= pd.Timestamp(end)
    return frame.loc[keep]


def per_segment(bars: pd.DataFrame, fn: object) -> pd.DataFrame:
    """Apply an indicator function to each gap-free segment separately (no bridging gaps)."""
    if bars.empty:
        raise InsufficientData("No stored bars for this asset.")
    parts = [fn(seg) for _, seg in bars.groupby(segment_ids(bars), sort=True)]  # type: ignore[operator]
    return pd.concat(parts).loc[bars.index]
