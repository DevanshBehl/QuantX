"""Today's forecasts for every asset and fund, from the same models the app shows."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import AppConfig, get_settings
from app.core.constants import CLASSES
from app.core.exceptions import QuantXError
from app.data.sessions import DEFAULT_EXCHANGE_TZ, is_global
from app.database.models import Asset
from app.database.repositories.market import load_bars
from app.features.labels import make_labels
from app.prediction import volatility as vol
from app.services import funds_service, live_service

OPENS: Final = {  # local opening time of each market
    DEFAULT_EXCHANGE_TZ: time(9, 30),
    "Asia/Kolkata": time(9, 15),
    "Asia/Hong_Kong": time(9, 30),
    "Europe/London": time(8, 0),
    "Europe/Berlin": time(9, 0),
}
EARLIEST_OPEN: Final = time(8, 0)  # a market that is not listed above


def deadline(asset_type: str, timezone: str | None, as_of: date) -> datetime:
    """The moment the market trades again after `as_of`. Holidays are not known here: the next
    weekday is assumed, which can only make the rule stricter. Crypto never stops, so its forecast
    must be made during the next (UTC) day."""
    if asset_type == "crypto":
        return datetime.combine(as_of + timedelta(days=2), time(0), UTC)
    day = as_of + timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    tz = timezone or DEFAULT_EXCHANGE_TZ
    return datetime.combine(day, OPENS.get(tz, EARLIEST_OPEN), ZoneInfo(tz)).astimezone(UTC)


@dataclass
class Batch:
    rows: list[dict[str, Any]] = field(default_factory=list)
    already: list[str] = field(default_factory=list)  # no new session since the last run
    late: list[str] = field(default_factory=list)  # the market has opened again
    unavailable: list[str] = field(default_factory=list)  # too little history
    problems: list[str] = field(default_factory=list)  # why a direction model gave nothing


def _directions(session: Session, cfg: AppConfig, problems: list[str]) -> dict[str, dict[str, Any]]:
    """Newest direction estimate per symbol. Without a model there is none; ranges still count."""
    out: dict[str, dict[str, Any]] = {}
    try:
        out |= {p["symbol"]: p for p in live_service.predictions(session, cfg)}
    except QuantXError as exc:
        problems.append(exc.message)
    found, meta, note = funds_service.estimates_or_note(session, cfg)
    if note:
        problems.append(note)
    for symbol, e in found.items():
        out[symbol] = e | {"model_version": meta["version"] if meta else ""}
    return out


def _base_rates(labels: list[pd.DataFrame], until: date) -> list[float]:
    """How often down, sideways and up happened in the development years."""
    known = pd.concat(labels)
    known = known.loc[known["label"].notna() & (known["label_end"] <= pd.Timestamp(until))]
    counts = known["label"].astype(int).value_counts().reindex(range(len(CLASSES)), fill_value=0)
    return [float(x) for x in (counts + 1) / (counts.sum() + len(CLASSES))]


def make(session: Session, cfg: AppConfig, now: datetime, saved: set[tuple[str, str]]) -> Batch:
    batch = Batch()
    meta = vol.newest(get_settings().quantx_artifact_dir)
    directions = _directions(session, cfg, batch.problems)
    wanted = [*cfg.universe, *cfg.funds]
    assets = {a.symbol: a for a in session.scalars(select(Asset).where(Asset.symbol.in_(wanted)))}
    bars = {s: b for s in wanted if s in assets and len(b := load_bars(session, s))}
    lab = cfg.labels
    labels = {
        s: make_labels(b, lab.horizon, lab.threshold_mode, lab.k, lab.fixed_threshold)
        for s, b in bars.items()
    }
    base: dict[bool, list[float]] = {}  # the main model and the funds' model each have their own
    for outside in {is_global(assets[s].timezone) for s in bars}:
        own = [v for s, v in labels.items() if is_global(assets[s].timezone) == outside]
        base[outside] = _base_rates(own, cfg.splits.calib_end)

    for symbol in wanted:
        if symbol not in bars:
            batch.unavailable.append(symbol)
            continue
        asset = assets[symbol]
        row = vol.measures(bars[symbol]).tail(1)
        as_of = row["date"].iloc[0].date()
        due = deadline(asset.asset_type, asset.timezone, as_of)
        if (symbol, as_of.isoformat()) in saved:
            batch.already.append(symbol)
            continue
        if now >= due:
            batch.late.append(symbol)
            continue
        needed = {c for h in vol.HORIZONS for m in ("formula", "simple")
                  for c in meta["horizons"][str(h)][m]["features"]}  # fmt: skip
        if row[sorted(needed)].isna().to_numpy().any():
            batch.unavailable.append(symbol)
            continue
        group = vol.group_of(asset.asset_type, asset.timezone)
        direction = directions.get(symbol)
        if direction and direction["as_of"] != as_of:
            direction = None  # the estimate is older than the price it would be judged from
        for h in vol.HORIZONS:
            out: dict[str, Any] = {
                "symbol": symbol,
                "grp": group,
                "currency": asset.currency,
                "as_of": as_of.isoformat(),
                "deadline": due.isoformat(timespec="seconds"),
                "sessions": h,
                "close": float(row["close"].iloc[0]),
                "shown": vol.used(meta, group, h)[0],
            }
            for method in ("formula", "simple"):
                entry = meta["horizons"][str(h)][method]
                daily = float(vol.formula(entry).variance(row)[0])
                low, high = (float(q * np.sqrt(daily * h)) for q in entry["move_quantiles"])
                out |= {f"{method}_var": daily, f"{method}_low": low, f"{method}_high": high}
            d = direction if h == lab.horizon else None
            rates = base[is_global(asset.timezone)]
            for i, name in enumerate(c.lower() for c in CLASSES):
                out[f"p_{name}"] = float(d["probabilities"][name]) if d else None
                out[f"base_{name}"] = rates[i] if d else None
            out["tau"] = float(labels[symbol]["tau"].iloc[-1]) if d else None
            out["status"] = d["status"] if d else None
            versions = {"volatility": meta["version"]}
            if d:
                versions["direction"] = d["model_version"]
            out["versions"] = json.dumps(versions)
            batch.rows.append(out)
    return batch
