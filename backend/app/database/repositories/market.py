"""Data access for assets, bars and data-quality reports (Module A tables)."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

import pandas as pd
from sqlalchemy import and_, delete, insert, not_, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AssetNotFound, InvalidParameter
from app.data.sessions import HOME_TIMEZONES, is_global
from app.data.types import AssetInfo, CleaningStats
from app.database.models import Asset, DataQualityReport, OhlcvBar

# The pool is what the main models and the detector are built on: everything except indices (never
# traded) and assets listed outside the US (own experimental model, see `is_global`).
IN_POOL = and_(
    Asset.asset_type != "index",
    or_(Asset.timezone.is_(None), Asset.timezone.in_(HOME_TIMEZONES)),
)
INDEX_IDS = select(Asset.id).where(Asset.asset_type == "index")
OUTSIDE_IDS = select(Asset.id).where(not_(IN_POOL))

_BATCH = 2_000  # rows per INSERT; stays well under SQLite's bound-parameter limit


def upsert_asset(session: Session, info: AssetInfo) -> Asset:
    """Create the asset, or fill in metadata the provider now knows. Never blanks a field."""
    asset = session.scalar(select(Asset).where(Asset.symbol == info.symbol))
    if asset is None:
        asset = Asset(symbol=info.symbol, asset_type=info.asset_type)
        session.add(asset)
    asset.asset_type = info.asset_type
    for field in ("name", "exchange", "currency", "timezone"):
        value = getattr(info, field)
        if value is not None:
            setattr(asset, field, value)
    session.flush()
    return asset


def get_asset(session: Session, symbol: str) -> Asset:
    asset = session.scalar(select(Asset).where(Asset.symbol == symbol))
    if asset is None:
        raise AssetNotFound(f"Symbol {symbol!r} is not in the asset universe.", {"symbol": symbol})
    return asset


def get_tradable_asset(session: Session, symbol: str) -> Asset:
    """get_asset, but refuses an index: nobody can buy one."""
    asset = get_asset(session, symbol)
    if asset.asset_type == "index":
        raise InvalidParameter(
            f"{symbol} is a market index, tracked for information only. Use a fund that follows "
            "it for predictions, risk and backtests.",
            {"symbol": symbol},
        )
    return asset


def get_pool_asset(session: Session, symbol: str) -> Asset:
    """get_tradable_asset, but also refuses assets the main models were not built for."""
    asset = get_tradable_asset(session, symbol)
    if is_global(asset.timezone):
        raise InvalidParameter(
            f"{symbol} is listed outside the US. The main model, detector and backtests cover US "
            "listings and crypto only; see the experimental estimates on the Market Indices page.",
            {"symbol": symbol, "timezone": asset.timezone},
        )
    return asset


def asset_group(asset: Asset) -> Literal["pool", "global", "index"]:
    if asset.asset_type == "index":
        return "index"
    return "global" if is_global(asset.timezone) else "pool"


def replace_bars(
    session: Session,
    asset_id: int,
    bars: pd.DataFrame,
    window_start: date,
    window_end: date | None,
    adj_mode: str,
    source: str,
) -> int:
    """Replace the asset's stored bars inside [window_start, window_end] with `bars`.

    Replacing (rather than merging row by row) matters for adjusted prices: after a dividend or
    split Yahoo rescales the whole history, so old and new rows must not be mixed. It also makes
    a re-run idempotent and drops rows that a stricter rule now rejects.
    """
    stmt = delete(OhlcvBar).where(OhlcvBar.asset_id == asset_id, OhlcvBar.date >= window_start)
    if window_end is not None:
        stmt = stmt.where(OhlcvBar.date <= window_end)
    session.execute(stmt)

    rows: list[dict[str, Any]] = [
        {
            "asset_id": asset_id,
            "date": d.date(),
            "open": o,
            "high": h,
            "low": lo,
            "close": c,
            "volume": v,
            "quality_flags": int(f),
            "adj_mode": adj_mode,
            "source": source,
        }
        for d, o, h, lo, c, v, f in bars[
            ["date", "open", "high", "low", "close", "volume", "quality_flags"]
        ].itertuples(index=False)
    ]
    for i in range(0, len(rows), _BATCH):
        session.execute(insert(OhlcvBar), rows[i : i + _BATCH])
    return len(rows)


def add_quality_report(
    session: Session, asset_id: int, stats: CleaningStats, snapshot_sha256: str | None
) -> DataQualityReport:
    report = DataQualityReport(
        asset_id=asset_id,
        rows_fetched=stats.rows_in,
        rows_stored=stats.rows_out,
        duplicates=stats.duplicates,
        rejected=stats.rejected,
        gaps=stats.gaps,
        first_date=stats.first_date,
        last_date=stats.last_date,
        snapshot_sha256=snapshot_sha256,
        details={
            "missing_close": stats.missing_close,
            "missing_ohl": stats.missing_ohl,
            "invalid_ohlc": stats.invalid_ohlc,
            "scale_glitch": stats.scale_glitch,
            "not_final": stats.not_final,
            "zero_volume": stats.zero_volume,
            "extreme_returns": stats.extreme_returns,
            "gap_ranges": [[a.isoformat(), b.isoformat()] for a, b in stats.gap_ranges],
        },
    )
    session.add(report)
    return report


def load_bars(
    session: Session, symbol: str, start: date | None = None, end: date | None = None
) -> pd.DataFrame:
    """Stored bars for one symbol as a DataFrame sorted by date."""
    asset = get_asset(session, symbol)
    stmt = select(
        OhlcvBar.date,
        OhlcvBar.open,
        OhlcvBar.high,
        OhlcvBar.low,
        OhlcvBar.close,
        OhlcvBar.volume,
        OhlcvBar.quality_flags,
    ).where(OhlcvBar.asset_id == asset.id)
    if start is not None:
        stmt = stmt.where(OhlcvBar.date >= start)
    if end is not None:
        stmt = stmt.where(OhlcvBar.date <= end)
    df = pd.DataFrame(session.execute(stmt.order_by(OhlcvBar.date)).all())
    if df.empty:
        return pd.DataFrame(
            columns=["date", "open", "high", "low", "close", "volume", "quality_flags"]
        )
    df["date"] = pd.to_datetime(df["date"])
    return df
