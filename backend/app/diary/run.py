"""One daily run: new prices, score what has come due, save today's forecasts, publish the page.

Everything lives in the diary's own folder, so the app's database, snapshots and reported results
never change:

* `prices.db`: a copy of the app's database made on the first run, then kept up to date. The whole
  history is downloaded each time, because a dividend rescales all earlier adjusted prices.
* `diary.db`: the forecasts and outcomes (`store.py`).
* `summary.json`: what the page shows. The app reads only this file, which is replaced in one step:
  the app may run in Docker, where sharing an open SQLite file with the laptop is not safe.
* `csv/`: each run's forecasts as plain text, for a backup outside the database.
"""

from __future__ import annotations

import csv
import fcntl
import json
import os
import sqlite3
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import AppConfig
from app.core.exceptions import QuantXError
from app.data.provider import MarketDataProvider
from app.database.session import make_engine
from app.diary import forecasts, scoring, store
from app.services.ingest_service import ingest

SUMMARY = "summary.json"
ATTEMPTS = 5  # after waking up, a laptop can take a few minutes to get online


class DiaryBusy(QuantXError):
    status_code, code = 409, "DIARY_BUSY"


def copy_database(source: Path, target: Path) -> None:
    """A consistent copy, also while the app is using the database."""
    part = target.with_suffix(".part")
    part.unlink(missing_ok=True)
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    dst = sqlite3.connect(part)
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()
    part.replace(target)


def _update_prices(
    sessions: Callable[[], Session],
    provider: MarketDataProvider,
    cfg: AppConfig,
    now: datetime,
    wait: float,
) -> list[str]:
    """Download every price history; returns the symbols that could not be updated."""
    todo = [*cfg.universe, *cfg.funds]
    for attempt in range(ATTEMPTS):
        if attempt:
            time.sleep(wait)
        result = ingest(
            sessions,
            provider,
            todo,
            cfg.data.start,
            max_gap_days=cfg.data.max_gap_days,
            now=now,
            funds=cfg.funds,
        )
        todo = [r.symbol for r in result.failed]
        if not todo:
            break
    return todo


def _publish(folder: Path, data: dict[str, Any]) -> None:
    part = folder / f"{SUMMARY}.part"
    part.write_text(json.dumps(data, allow_nan=False))
    os.replace(part, folder / SUMMARY)


def _export(folder: Path, made_at: datetime, rows: list[dict[str, Any]]) -> None:
    folder.mkdir(exist_ok=True)
    with open(folder / f"{made_at:%Y-%m-%dT%H%M%SZ}.csv", "x", newline="") as fh:
        writer = csv.DictWriter(fh, ["made_at", *store.COLUMNS])
        writer.writeheader()
        writer.writerows({"made_at": made_at.isoformat(timespec="seconds")} | r for r in rows)


def run(
    folder: Path,
    database: Path,
    cfg: AppConfig,
    provider: MarketDataProvider,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    wait: float = 60,
) -> dict[str, Any]:
    """Safe to repeat: a session that already has a forecast keeps the one it has."""
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise DiaryBusy("Another diary run is still going.") from exc
        prices = folder / "prices.db"
        if not prices.exists():
            copy_database(database, prices)
        engine = make_engine(prices)
        con = store.connect(folder / "diary.db")
        try:
            sessions = sessionmaker(bind=engine, expire_on_commit=False)
            failed = _update_prices(sessions, provider, cfg, now(), wait)
            with sessions() as session:
                scored = scoring.score(session, con, now())
                batch = forecasts.make(session, cfg, now(), store.saved_keys(con))
                # Judged again at the moment of saving: a slow run must not slip past an opening.
                made = now()
                rows = [r for r in batch.rows if made < datetime.fromisoformat(r["deadline"])]
                late = sorted({*batch.late, *(r["symbol"] for r in batch.rows if r not in rows)})
                notes = {
                    "already": batch.already,
                    "late": late,
                    "unavailable": batch.unavailable,
                    "not_updated": failed,
                    "problems": batch.problems,
                }
                store.add_run(con, made.isoformat(timespec="seconds"), rows, notes)
                if rows:
                    _export(folder / "csv", made, rows)
                _publish(folder, scoring.summary(session, con, now()))
        finally:
            con.close()
            engine.dispose()
    return {"saved": len(rows), "scored": scored, **notes}
