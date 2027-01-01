"""Unusual index moves over the stored bars, cached until the index bars or settings change."""

from __future__ import annotations

import threading
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import AppConfig
from app.core.exceptions import InsufficientData
from app.database.models import OhlcvBar
from app.database.repositories.market import INDEX_IDS, load_bars
from app.manipulation.index_moves import IndexMoves
from app.services.index_service import stored_indices

_lock = threading.Lock()
_cache: dict[str, Any] = {}


def moves(session: Session, cfg: AppConfig) -> IndexMoves:
    symbols = [a.symbol for a in stored_indices(session, cfg.indices)]
    version = session.execute(
        select(func.count(), func.max(OhlcvBar.date), func.max(OhlcvBar.ingested_at)).where(
            OhlcvBar.asset_id.in_(INDEX_IDS)
        )
    ).one()
    key = (
        tuple(symbols),
        tuple(version),
        cfg.index_alerts.model_dump_json(),
        cfg.splits.train_end,
        str(session.get_bind().engine.url),
    )
    with _lock:
        if _cache.get("key") == key:
            return _cache["value"]  # type: ignore[no-any-return]
        bars = {s: b for s in symbols if len(b := load_bars(session, s))}
        try:
            value = IndexMoves.fit(bars, cfg.index_alerts, cfg.splits.train_end)
        except ValueError as exc:
            raise InsufficientData(
                "Not enough index history before the end of the training split to say what is "
                "unusual.",
                {"reason": str(exc)},
            ) from exc
        _cache.update(key=key, value=value)
        return value
