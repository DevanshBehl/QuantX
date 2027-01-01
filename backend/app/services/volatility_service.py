"""The volatility forecast for every stored asset and fund (`prediction/volatility.py`)."""

from __future__ import annotations

import threading
from typing import Any

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import AppConfig, get_settings
from app.database.models import Asset, OhlcvBar
from app.database.repositories.market import load_bars
from app.prediction import volatility as vol
from app.risk.measures import periods_per_year

_lock = threading.Lock()
_cache: dict[str, Any] = {}


def forecasts(session: Session, cfg: AppConfig) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Newest forecast per asset with enough history, and the experiment's metadata.

    Raises ModelUnavailable before the experiment has been run."""
    meta = vol.newest(get_settings().quantx_artifact_dir)
    assets = list(
        session.scalars(
            select(Asset)
            .where(Asset.is_active.is_(True), Asset.asset_type != "index")
            .order_by(Asset.symbol)
        )
    )
    stored = session.execute(
        select(func.count(), func.max(OhlcvBar.date), func.max(OhlcvBar.ingested_at))
    ).one()
    symbols = tuple((a.symbol, a.asset_type, a.timezone) for a in assets)
    key = (meta["version"], tuple(stored), symbols, str(session.get_bind().engine.url))
    with _lock:
        if _cache.get("key") != key:
            found = [f for a in assets if (f := _forecast(session, a, meta))]
            _cache.update(key=key, value=found)
        return _cache["value"], meta


def _forecast(session: Session, asset: Asset, meta: dict[str, Any]) -> dict[str, Any] | None:
    group = vol.group_of(asset.asset_type, asset.timezone)
    plans = [(h, *vol.used(meta, group, h)) for h in vol.HORIZONS]
    needed = {f"var_{vol.LONG}"}.union(*(entry["features"] for _, _, entry in plans))
    bars = load_bars(session, asset.symbol)
    if bars.empty:
        return None
    row = vol.measures(bars).tail(1)
    if row[sorted(needed)].isna().to_numpy().any():
        return None  # too little history since the start or the last gap
    year = periods_per_year(asset.asset_type)
    close = float(row["close"].iloc[0])
    horizons = []
    for h, method, entry in plans:
        daily = float(vol.formula(entry).variance(row)[0])
        low, high = (close * float(np.exp(q * np.sqrt(daily * h))) for q in entry["move_quantiles"])
        horizons.append(
            {
                "sessions": h,
                "method": method,
                "volatility": float(np.sqrt(daily * year)),
                "range_low": low,
                "range_high": high,
            }
        )
    return {
        "symbol": asset.symbol,
        "name": asset.name,
        "currency": asset.currency or "USD",
        "group": group,
        "as_of": row["date"].iloc[0].date(),
        "close": close,
        "usual_volatility": float(np.sqrt(np.exp(row[f"var_{vol.LONG}"].iloc[0]) * year)),
        "horizons": horizons,
    }
