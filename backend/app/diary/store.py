"""The diary's own database. Rows can only be added: triggers refuse every change and deletion,
and each run's hash covers its forecasts and the previous run's hash, so an edit made around the
triggers shows up in `broken_runs`."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Final

COLUMNS: Final = (
    "symbol",
    "grp",
    "currency",
    "as_of",  # the last finished session the forecast knows
    "deadline",  # when that market trades again: a forecast made later does not count
    "sessions",
    "close",
    # direction (5 sessions only; empty for 20)
    "p_down",
    "p_sideways",
    "p_up",
    "base_down",  # the simple guess: how often each outcome happened up to mid 2022
    "base_sideways",
    "base_up",
    "tau",  # a move beyond ±tau (log return) counts as up or down
    "status",
    # daily variance, and the price range as log returns from the close
    "formula_var",
    "formula_low",
    "formula_high",
    "simple_var",
    "simple_low",
    "simple_high",
    "shown",  # which of the two the app shows for this group: formula | simple
    "versions",
)

_TEXT = {"symbol", "grp", "currency", "as_of", "deadline", "status", "shown", "versions"}
_OPTIONAL = {
    "currency", "p_down", "p_sideways", "p_up", "base_down", "base_sideways", "base_up",
    "tau", "status",
}  # fmt: skip


def _column(name: str) -> str:
    kind = "TEXT" if name in _TEXT else "INTEGER" if name == "sessions" else "REAL"
    return f"{name} {kind}{'' if name in _OPTIONAL else ' NOT NULL'}"


_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY, started_at TEXT NOT NULL, saved INTEGER NOT NULL,
  notes TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forecasts (
  id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id), made_at TEXT NOT NULL,
  {", ".join(_column(c) for c in COLUMNS)},
  UNIQUE (symbol, as_of, sessions));
CREATE TABLE IF NOT EXISTS outcomes (
  forecast_id INTEGER PRIMARY KEY REFERENCES forecasts(id), scored_at TEXT NOT NULL,
  end_date TEXT NOT NULL, move REAL NOT NULL, variance REAL NOT NULL);
""" + "".join(
    f"CREATE TRIGGER IF NOT EXISTS {t}_no_{verb.lower()} BEFORE {verb} ON {t} "
    f"BEGIN SELECT RAISE(ABORT, 'the diary is append-only'); END;\n"
    for t in ("runs", "forecasts", "outcomes")
    for verb in ("UPDATE", "DELETE")
)


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(_SCHEMA)
    return con


def _digest(previous: str, made_at: str, rows: Iterable[dict[str, Any]]) -> str:
    body = json.dumps([made_at, [[r[c] for c in COLUMNS] for r in rows]])
    return hashlib.sha256((previous + body).encode()).hexdigest()


def add_run(
    con: sqlite3.Connection, made_at: str, rows: list[dict[str, Any]], notes: dict[str, Any]
) -> int:
    """Save one run and its forecasts together, or nothing at all."""
    last = con.execute("SELECT hash FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    with con:
        run = con.execute(
            "INSERT INTO runs (started_at, saved, notes, hash) VALUES (?, ?, ?, ?)",
            (
                made_at,
                len(rows),
                json.dumps(notes),
                _digest(last["hash"] if last else "", made_at, rows),
            ),
        ).lastrowid
        marks = ", ".join("?" * (len(COLUMNS) + 2))
        con.executemany(
            f"INSERT INTO forecasts (run_id, made_at, {', '.join(COLUMNS)}) VALUES ({marks})",
            [(run, made_at, *(r[c] for c in COLUMNS)) for r in rows],
        )
    return int(run or 0)


def broken_runs(con: sqlite3.Connection) -> list[int]:
    """Runs whose stored forecasts no longer match the hash taken when they were saved."""
    previous, bad = "", []
    for run in con.execute("SELECT * FROM runs ORDER BY id").fetchall():
        rows = con.execute("SELECT * FROM forecasts WHERE run_id = ? ORDER BY id", (run["id"],))
        if _digest(previous, run["started_at"], [dict(r) for r in rows]) != run["hash"]:
            bad.append(int(run["id"]))
        previous = run["hash"]
    return bad


def saved_keys(con: sqlite3.Connection) -> set[tuple[str, str]]:
    return {(r[0], r[1]) for r in con.execute("SELECT DISTINCT symbol, as_of FROM forecasts")}


def waiting(con: sqlite3.Connection) -> list[sqlite3.Row]:
    return con.execute(
        "SELECT f.* FROM forecasts f LEFT JOIN outcomes o ON o.forecast_id = f.id "
        "WHERE o.forecast_id IS NULL ORDER BY f.id"
    ).fetchall()


def add_outcomes(con: sqlite3.Connection, rows: list[tuple[int, str, str, float, float]]) -> None:
    with con:
        con.executemany("INSERT INTO outcomes VALUES (?, ?, ?, ?, ?)", rows)
