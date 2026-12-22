"""The anomaly detector over the stored data, with an in-process cache.

Fitting the detector (the Layer 1 reference and the yearly Isolation Forests) and scoring every
asset takes ~10 s on the full universe, so the result is cached and recomputed only when the
stored bars change (`market_data.fingerprint`). One process, one user: no external cache needed.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import date
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from app.core.config import AppConfig
from app.core.exceptions import InsufficientData
from app.manipulation.explain import make_alert
from app.manipulation.scoring import CATEGORIES, Detector, episodes
from app.services.market_data import all_bars, fingerprint

_lock = threading.Lock()
_cache: dict[str, Any] = {}


@dataclass
class Scored:
    table: pd.DataFrame  # one row per asset-day: symbol, date, every layer, sas, category, …
    data_as_of: date | None


def scored(session: Session, cfg: AppConfig) -> Scored:
    key = (fingerprint(session), cfg.detector.model_dump_json(), str(cfg.splits.train_end))
    with _lock:
        if _cache.get("key") == key:
            return _cache["value"]  # type: ignore[no-any-return]
        bars = all_bars(session)
        if not bars:
            raise InsufficientData("No stored bars: ingest data first.")
        try:
            detector = Detector.fit(bars, cfg)
        except ValueError as exc:
            raise InsufficientData(
                "Not enough history before the end of the training split to fit the detector.",
                {"reason": str(exc)},
            ) from exc
        table = detector.score_all(bars)
        value = Scored(table, key[0][1])
        _cache.update(key=key, value=value)
        return value


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def category_rank(category: str) -> int:
    return CATEGORIES.index(category.upper())


def alerts(table: pd.DataFrame, threshold: float) -> list[dict[str, Any]]:
    """One alert per episode (days ≥ threshold merged across short gaps), at its peak day."""
    out = []
    for e in episodes(table, threshold).itertuples():
        rows = table.loc[(table["symbol"] == e.symbol) & (table["date"] == e.peak_date)]
        alert = make_alert(e.symbol, rows.iloc[0])
        alert["episode"] = {"start": e.start.date(), "end": e.end.date(), "days": int(e.days)}
        out.append(alert)
    return sorted(out, key=lambda a: (-a["score"], a["symbol"]))
