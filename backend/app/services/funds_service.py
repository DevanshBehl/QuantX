"""Global index funds (config `funds`): prices, and estimates from the experimental model.

The estimates come from `prediction/global_funds.py`'s newest artifact, not from the registry's
active model. They need a stored US session at most 7 days older than the fund's bar, so an
estimate can be older than the fund's last price when the US data is behind.
"""

from __future__ import annotations

import threading
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.backtesting import fund_strategies
from app.core.config import AppConfig, get_settings
from app.core.exceptions import InsufficientData, InvalidParameter, ModelUnavailable
from app.data.loader import SnapshotData
from app.data.provider import normalize_symbol
from app.data.sessions import is_global
from app.database.models import Asset, OhlcvBar
from app.database.repositories.market import get_asset, load_bars
from app.decision.batch import data_ok
from app.features.feature_pipeline import build_dataset
from app.prediction import global_funds
from app.prediction.calibration.abstention import Context, abstain, history_counts, out_of_range

_lock = threading.Lock()
_cache: dict[str, Any] = {}


def stored_funds(session: Session, cfg: AppConfig) -> list[Asset]:
    """The configured funds that have been ingested, in config order."""
    rows = {
        a.symbol: a
        for a in session.scalars(select(Asset).where(Asset.symbol.in_(list(cfg.funds))))
        if is_global(a.timezone)
    }
    return [rows[s] for s in cfg.funds if s in rows]


def backtest(
    session: Session, cfg: AppConfig, symbol: str, years: int | None
) -> tuple[Asset, dict[str, dict[str, Any]]]:
    """The model-free rules on one configured fund, over its last `years` (default: since 2014)."""
    asset = get_asset(session, normalize_symbol(symbol))
    if asset.symbol not in cfg.funds or not is_global(asset.timezone):
        raise InvalidParameter(
            f"{asset.symbol} is not one of the global index funds.", {"symbol": asset.symbol}
        )
    bars = load_bars(session, asset.symbol)
    start: date = fund_strategies.EARLIEST
    if years is not None and len(bars):
        start = (bars["date"].max() - pd.DateOffset(years=years)).date()
    costs = fund_strategies.Costs(cfg.costs.commission_bps / 1e4, cfg.costs.slippage_bps / 1e4)
    return asset, fund_strategies.compare(bars, cfg.backtest.initial_capital, costs, start)


def estimates(session: Session, cfg: AppConfig) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Newest estimate per fund, and the model's metadata.

    Raises ModelUnavailable before the experiment has been run, InsufficientData without SPY."""
    model, meta = global_funds.newest(get_settings().quantx_artifact_dir)
    funds = stored_funds(session, cfg)
    symbols = [cfg.benchmark, *(a.symbol for a in funds)]
    version = session.execute(
        select(func.count(), func.max(OhlcvBar.date), func.max(OhlcvBar.ingested_at))
        .join(Asset, Asset.id == OhlcvBar.asset_id)
        .where(Asset.symbol.in_(symbols))
    ).one()
    key = (
        meta["version"],
        tuple(symbols),
        tuple(version),
        cfg.model_dump_json(),
        str(session.get_bind().engine.url),
    )
    with _lock:
        if _cache.get("key") != key:
            _cache.update(key=key, value=_estimate(session, cfg, funds, model, meta))
        return _cache["value"], meta


def _estimate(
    session: Session, cfg: AppConfig, funds: list[Asset], model: Any, meta: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    bench = session.scalar(select(Asset).where(Asset.symbol == cfg.benchmark))
    spy = load_bars(session, cfg.benchmark) if bench is not None else pd.DataFrame()
    if spy.empty:
        raise InsufficientData(f"The benchmark {cfg.benchmark} has no stored bars.")
    bars = {a.symbol: b for a in funds if len(b := load_bars(session, a.symbol))}
    assets = {a.symbol: {"asset_type": a.asset_type, "timezone": a.timezone} for a in funds}
    data = SnapshotData(Path("."), "database", {}, assets, {cfg.benchmark: spy, **bars})
    frame = build_dataset(data, cfg).frame
    frame["history"] = history_counts(frame)
    rows = frame.loc[frame["has_features"] & frame["symbol"].isin(list(bars))]
    if rows.empty:
        return {}
    rows = rows.loc[rows.groupby("symbol")["date"].idxmax()]
    x = rows[list(meta["feature_list"])].to_numpy("float64")
    probs = np.asarray(model.predict_proba(x), dtype="float64")
    ctx = Context(
        history=rows["history"].to_numpy(dtype="int64"),
        data_ok=data_ok(rows["quality_flags"]),
        feature_in_range=~out_of_range(rows, meta["feature_ranges"]),
        model_reliable=bool(meta["reliability"]["reliable"]),
    )
    status, reasons = abstain(probs, cfg.abstention, ctx)
    return {
        symbol: {
            "as_of": day.date(),
            "probabilities": {"down": float(p[0]), "sideways": float(p[1]), "up": float(p[2])},
            "status": str(st),
            "abstain_reasons": list(rs),
        }
        for symbol, day, p, st, rs in zip(
            rows["symbol"], rows["date"], probs, status, reasons, strict=True
        )
    }


def estimates_or_note(
    session: Session, cfg: AppConfig
) -> tuple[dict[str, dict[str, Any]], dict[str, Any] | None, str | None]:
    """`estimates`, but prices can still be shown when there is no model: (found, meta, note)."""
    try:
        found, meta = estimates(session, cfg)
    except (ModelUnavailable, InsufficientData) as exc:
        return {}, None, exc.message
    return found, meta, None
