"""What happened after each saved forecast, and how the forecasts compare with simple guesses."""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.core.constants import CLASSES
from app.database.repositories.market import get_asset, load_bars
from app.diary import store
from app.diary.forecasts import deadline
from app.prediction import volatility as vol

NAMES = [c.lower() for c in CLASSES]


def score(session: Session, con: sqlite3.Connection, now: datetime) -> int:
    """Record the outcome of every forecast whose sessions have all happened. Returns come from
    the newest prices alone, so a later dividend adjustment cannot distort them."""
    done = []
    rows = store.waiting(con)
    for symbol in sorted({r["symbol"] for r in rows}):
        seen = vol.measures(load_bars(session, symbol)).set_index("date")
        for r in (x for x in rows if x["symbol"] == symbol):
            day, h = pd.Timestamp(r["as_of"]), r["sessions"]
            if day not in seen.index or pd.isna(seen.at[day, f"move_{h}"]):
                continue
            done.append(
                (
                    int(r["id"]),
                    now.isoformat(timespec="seconds"),
                    seen.at[day, f"end_{h}"].date().isoformat(),
                    float(seen.at[day, f"move_{h}"]),
                    float(seen.at[day, f"actual_{h}"]),
                )
            )
    store.add_outcomes(con, done)
    return len(done)


def missed(session: Session, con: sqlite3.Connection, now: datetime) -> list[dict[str, Any]]:
    """Sessions since each symbol's first forecast that were never forecast in time."""
    saved = store.saved_keys(con)
    out = []
    for symbol in sorted({s for s, _ in saved}):
        asset = get_asset(session, symbol)
        first = min(d for s, d in saved if s == symbol)
        for day in load_bars(session, symbol, start=date.fromisoformat(first))["date"]:
            d = day.date()
            if (symbol, d.isoformat()) not in saved and now >= deadline(
                asset.asset_type, asset.timezone, d
            ):
                out.append({"symbol": symbol, "date": d.isoformat()})
    return out


def _periods(rows: pd.DataFrame) -> int:
    """How many forecasts of one length fit one after another without overlapping."""
    n, end = 0, ""
    for start, stop in sorted(set(zip(rows["as_of"], rows["end_date"], strict=True))):
        if start >= end:
            n, end = n + 1, stop
    return n


def _inside(rows: pd.DataFrame, method: pd.Series | str) -> pd.Series:
    def bound(side: str) -> pd.Series:
        if isinstance(method, str):
            return rows[f"{method}_{side}"]
        return rows[f"formula_{side}"].where(method == "formula", rows[f"simple_{side}"])

    return (rows["move"] >= bound("low")) & (rows["move"] <= bound("high"))


def _by_group(done: pd.DataFrame) -> list[dict[str, Any]]:
    out = []
    for (group, h), g in done.groupby(["grp", "sessions"], sort=True):
        actual = g["variance"].to_numpy("float64")
        errors = {
            m: float(vol.qlike(actual, g[f"{m}_var"].to_numpy("float64")).mean())
            for m in ("formula", "simple")
        }
        out.append(
            {
                "group": group,
                "sessions": int(h),
                "scored": len(g),
                "periods": _periods(g),
                "shown": g["shown"].iloc[-1],
                "inside": float(_inside(g, g["shown"]).mean()),
                "inside_simple": float(_inside(g, "simple").mean()),
                "volatility_error": errors["formula"],
                "volatility_error_simple": errors["simple"],
            }
        )
    return out


def _labels(rows: pd.DataFrame) -> pd.Series:
    up, down = rows["move"] > rows["tau"], rows["move"] < -rows["tau"]
    return pd.Series(np.select([down, up], [0, 2], 1), index=rows.index)


def _direction(done: pd.DataFrame) -> list[dict[str, Any]]:
    """The two direction models are scored apart: they are different models."""
    out = []
    rows = done.loc[done["p_up"].notna()]
    for outside, g in rows.groupby(rows["grp"] == vol.GROUPS[2]):
        y = _labels(g).to_numpy()
        at = np.arange(len(g))
        entry: dict[str, Any] = {
            "model": "Global index funds" if outside else "US stocks, ETFs and crypto",
            "scored": len(g),
            "periods": _periods(g),
        }
        for kind, suffix in (("p", ""), ("base", "_simple")):
            p = g[[f"{kind}_{n}" for n in NAMES]].to_numpy("float64")
            entry[f"log_loss{suffix}"] = float(-np.log(np.clip(p[at, y], 1e-15, 1)).mean())
            entry[f"right{suffix}"] = float((p.argmax(axis=1) == y).mean())
        out.append(entry)
    return out


def _course(done: pd.DataFrame, h: int) -> list[dict[str, Any]]:
    """The share of prices inside their range so far, by the day the outcome was known."""
    rows = done.loc[done["sessions"] == h].sort_values("end_date")
    if rows.empty:
        return []
    inside = _inside(rows, rows["shown"]).astype(float)
    running = (inside.cumsum() / np.arange(1, len(rows) + 1)).groupby(rows["end_date"]).last()
    return [{"date": d, "inside": float(v)} for d, v in running.items()]


def _view(r: pd.Series) -> dict[str, Any]:
    low, high = (float(r["close"] * np.exp(r[f"{r['shown']}_{s}"])) for s in ("low", "high"))
    has = pd.notna(r["p_up"])
    out: dict[str, Any] = {
        "symbol": r["symbol"],
        "currency": r["currency"] or "USD",
        "as_of": r["as_of"],
        "made_at": r["made_at"],
        "sessions": int(r["sessions"]),
        "close": float(r["close"]),
        "range_low": low,
        "range_high": high,
        "probabilities": {n: float(r[f"p_{n}"]) for n in NAMES} if has else None,
    }
    if pd.notna(r["end_date"]):
        out["outcome"] = {
            "date": r["end_date"],
            "price": float(r["close"] * np.exp(r["move"])),  # in the prices of the forecast day
            "move": float(np.expm1(r["move"])),
            "inside": bool(r["inside"]),
            "direction": NAMES[int(r["label"])].upper() if has else None,
        }
    return out


def summary(session: Session, con: sqlite3.Connection, now: datetime) -> dict[str, Any]:
    """Everything the diary page shows."""
    rows = pd.DataFrame(
        [
            dict(r)
            for r in con.execute(
                "SELECT f.*, o.end_date, o.move, o.variance FROM forecasts f "
                "LEFT JOIN outcomes o ON o.forecast_id = f.id ORDER BY f.id"
            )
        ]
    )
    runs = con.execute("SELECT * FROM runs ORDER BY id").fetchall()
    gaps = missed(session, con, now)
    out: dict[str, Any] = {
        "updated_at": now.isoformat(timespec="seconds"),
        "started_at": runs[0]["started_at"] if runs else None,
        "runs": len(runs),
        "intact": not store.broken_runs(con),
        "last_notes": json.loads(runs[-1]["notes"]) if runs else {},
        "range_share": vol.RANGE_SHARE,
        "saved": len(rows),
        "scored": 0,
        "days": [],
        "missed": gaps,
        "ranges": [],
        "direction": [],
        "course": [],
        "latest": [],
        "recent": [],
        "versions": [],
    }
    if rows.empty:
        return out
    # a column that is empty everywhere (no direction model) arrives as objects, not numbers
    numbers = [*(f"{k}_{n}" for k in ("p", "base") for n in NAMES), "tau", "move", "variance"]
    rows[numbers] = rows[numbers].astype("float64")
    done = rows.loc[rows["end_date"].notna()]
    rows["inside"] = _inside(rows, rows["shown"])
    rows["label"] = _labels(rows)
    day_rows = rows.drop_duplicates(["symbol", "as_of"]).groupby("as_of").size()
    lost = pd.Series([g["date"] for g in gaps], dtype="object").value_counts()
    newest = rows.loc[rows["as_of"] == rows.groupby("symbol")["as_of"].transform("max")]
    out |= {
        "scored": len(done),
        "days": [
            {"date": d, "saved": int(day_rows.get(d, 0)), "missed": int(lost.get(d, 0))}
            for d in sorted({*day_rows.index, *lost.index})
        ],
        "ranges": _by_group(done),
        "direction": _direction(done),
        "course": _course(done, vol.HORIZONS[0]),
        "latest": [_view(r) for _, r in newest.iterrows()],
        "recent": [
            _view(r)
            for _, r in rows.loc[done.index]
            .sort_values(["end_date", "symbol"], ascending=[False, True])
            .head(100)
            .iterrows()
        ],
        "versions": sorted({v for text in rows["versions"] for v in json.loads(text).values()}),
    }
    return out
