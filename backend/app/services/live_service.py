"""Predictions and trading signals from the stored data and the active model (#10, #14, #15).

The modelling dataset is rebuilt from the database bars (same code as training), and the active
model version from the registry is applied to the requested rows. Abstention uses the same
checks as in evaluation, with the feature ranges stored in the model's metadata. Signals add
the anomaly score and the decision engine. Both the dataset and the loaded model are cached in
the process until the stored bars or the active version change.

Class returns μ for the decision engine are estimated on the calibration split of this dataset
(plan §14.2).
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import AppConfig
from app.core.constants import CLASSES
from app.core.exceptions import InsufficientData, InvalidParameter, ModelUnavailable
from app.data.loader import SnapshotData
from app.data.provider import normalize_symbol
from app.database.models import Asset, ModelVersion
from app.database.repositories.market import get_pool_asset
from app.decision.batch import data_ok, make_inputs
from app.decision.engine import Signal, Thresholds, decide
from app.decision.expected_return import ClassReturns, estimate_class_returns
from app.features.feature_pipeline import Dataset, build_dataset
from app.features.splits import select as select_split
from app.prediction import registry
from app.prediction.calibration.abstention import Context, abstain, history_counts, out_of_range
from app.services import anomaly_service
from app.services.market_data import all_bars, fingerprint

_lock = threading.Lock()
_cache: dict[str, Any] = {}


@dataclass
class Live:
    ds: Dataset
    history: pd.Series  # bars before each row of ds.frame
    model: Any
    meta: dict[str, Any]
    version: ModelVersion
    mu: ClassReturns


def _dataset(session: Session, cfg: AppConfig) -> tuple[Dataset, pd.Series]:
    key = (fingerprint(session), cfg.labels.model_dump_json(), cfg.splits.model_dump_json())
    if _cache.get("ds_key") == key:
        return _cache["ds"]  # type: ignore[no-any-return]
    bars = all_bars(session)
    if cfg.benchmark not in bars:
        raise InsufficientData(f"The benchmark {cfg.benchmark} has no stored bars.")
    types = {sym: kind for sym, kind in session.execute(select(Asset.symbol, Asset.asset_type))}
    data = SnapshotData(
        Path("."), "database", {}, {s: {"asset_type": t} for s, t in types.items()}, bars
    )
    ds = build_dataset(data, cfg)
    value = (ds, pd.Series(history_counts(ds.frame), index=ds.frame.index))
    _cache.update(ds_key=key, ds=value)
    return value


def _model(session: Session) -> tuple[Any, dict[str, Any], ModelVersion]:
    row = registry.active_version(session)
    if row is None:
        raise ModelUnavailable("No active model version: run ml/training/calibrate_models.py.")
    if _cache.get("model_key") != row.version:
        model, meta = registry.load_model(row)
        _cache.update(model_key=row.version, model=(model, meta, row))
    return _cache["model"]  # type: ignore[no-any-return]


def live(session: Session, cfg: AppConfig) -> Live:
    if cfg.labels.threshold_mode != "vol_scaled":
        raise InvalidParameter(
            "The decision engine needs vol-scaled labels (labels.threshold_mode)."
        )
    with _lock:
        ds, history = _dataset(session, cfg)
        model, meta, row = _model(session)
        calib = select_split(ds.usable, "calib")
        if calib.empty:
            raise InsufficientData(
                "No labelled rows in the calibration period to estimate class returns from."
            )
        mu_key = (_cache.get("ds_key"), "mu")
        if _cache.get("mu_key") != mu_key:
            _cache.update(mu_key=mu_key, mu=estimate_class_returns(calib, cfg.labels.k, "calib"))
        return Live(ds, history, model, meta, row, _cache["mu"])


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def _rows(lv: Live, symbol: str | None, as_of: date | None) -> pd.DataFrame:
    """Each asset's newest row with complete features on or before `as_of`."""
    f = lv.ds.frame.loc[lv.ds.frame["has_features"]]
    if symbol is not None:
        f = f.loc[f["symbol"] == symbol]
    if as_of is not None:
        f = f.loc[f["date"] <= pd.Timestamp(as_of)]
    if f.empty:
        raise InsufficientData(
            "No day with complete features"
            + (f" for {symbol}" if symbol else "")
            + (f" on or before {as_of}" if as_of else "")
            + ".",
            {"needs": "about 60 bars of history and the benchmark on the same days"},
        )
    return f.loc[f.groupby("symbol")["date"].idxmax()].sort_values("symbol")


def _predict(lv: Live, rows: pd.DataFrame, cfg: AppConfig) -> tuple[np.ndarray, Any, Any]:
    features = list(lv.meta["feature_list"])
    probs = np.asarray(lv.model.predict_proba(rows[features].to_numpy("float64")), "float64")
    ranges = lv.meta.get("feature_ranges")
    ctx = Context(
        history=lv.history.loc[rows.index].to_numpy(),
        data_ok=data_ok(rows["quality_flags"]),
        feature_in_range=~out_of_range(rows, ranges) if ranges else None,
        model_reliable=bool(lv.version.is_reliable),
    )
    status, reasons = abstain(probs, cfg.abstention, ctx)
    return probs, status, reasons


def _check_horizon(lv: Live, horizon: int | None) -> None:
    if horizon is not None and horizon != lv.version.horizon:
        raise InvalidParameter(
            f"No trained model for horizon {horizon}; the active model predicts "
            f"{lv.version.horizon} bars ahead.",
            {"available": [lv.version.horizon]},
        )


def _prediction(
    lv: Live, row: pd.Series, p: np.ndarray, status: str, reasons: list[str], cfg: AppConfig
) -> dict[str, Any]:
    day = row["date"].date()
    return {
        "symbol": row["symbol"],
        "as_of": day,
        "horizon": lv.version.horizon,
        "probabilities": {"up": float(p[2]), "down": float(p[0]), "sideways": float(p[1])},
        "predicted_class": CLASSES[int(np.argmax(p))] if status == "OK" else None,
        "status": status,
        "abstain_reasons": list(reasons),
        "calibration_method": lv.version.calibration_method or "none",
        "model_version": lv.version.version,
        "is_model_reliable": bool(lv.version.is_reliable),
        "in_sample": day <= cfg.splits.calib_end,
        # simple returns from the log-return features (scanner columns)
        "change_1d": _simple(row.get("logret_1")),
        "change_5d": _simple(row.get("ret_5")),
    }


def _simple(log_return: object) -> float | None:
    v = float(log_return) if log_return is not None else float("nan")  # type: ignore[arg-type]
    return float(np.expm1(v)) if np.isfinite(v) else None


def prediction(
    session: Session,
    cfg: AppConfig,
    symbol: str,
    horizon: int | None = None,
    as_of: date | None = None,
) -> dict[str, Any]:
    sym = get_pool_asset(session, normalize_symbol(symbol)).symbol
    lv = live(session, cfg)
    _check_horizon(lv, horizon)
    rows = _rows(lv, sym, as_of)
    probs, status, reasons = _predict(lv, rows, cfg)
    return _prediction(lv, rows.iloc[0], probs[0], str(status[0]), reasons[0], cfg)


def predictions(session: Session, cfg: AppConfig) -> list[dict[str, Any]]:
    """The newest prediction for every asset."""
    lv = live(session, cfg)
    rows = _rows(lv, None, None)
    probs, status, reasons = _predict(lv, rows, cfg)
    return [
        _prediction(lv, rows.iloc[i], probs[i], str(status[i]), reasons[i], cfg)
        for i in range(len(rows))
    ]


def _sas(session: Session, cfg: AppConfig, rows: pd.DataFrame) -> pd.DataFrame | None:
    try:
        table = anomaly_service.scored(session, cfg).table
    except InsufficientData:
        return None
    merged = rows[["symbol", "date"]].merge(
        table[["symbol", "date", "sas", "category"]], on=["symbol", "date"], how="left"
    )
    merged.index = rows.index
    return merged


def signals(
    session: Session,
    cfg: AppConfig,
    symbol: str | None = None,
    as_of: date | None = None,
    thresholds: Thresholds | None = None,
) -> list[tuple[Signal, dict[str, Any]]]:
    """Signals (with their predictions) for one asset or, with symbol None, the universe."""
    sym = get_pool_asset(session, normalize_symbol(symbol)).symbol if symbol else None
    lv = live(session, cfg)
    rows = _rows(lv, sym, as_of)
    probs, status, reasons = _predict(lv, rows, cfg)
    inputs = make_inputs(
        rows,
        probs,
        status,
        reasons,
        bool(lv.version.is_reliable),
        cfg.labels.k,
        _sas(session, cfg, rows),
    )
    t = thresholds or Thresholds.from_config(cfg.decision)
    out = []
    for i, x in enumerate(inputs):
        sig = decide(x, lv.mu, t, cfg.costs, cfg.risk)
        out.append((sig, _prediction(lv, rows.iloc[i], probs[i], str(status[i]), reasons[i], cfg)))
    return out
