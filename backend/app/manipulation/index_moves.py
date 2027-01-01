"""Unusual moves in market indices, from prices only.

The Suspicious Activity Score does not fit an index: its rules look for pump-and-dump shapes (a 15%
rise in five days, volume spikes), and index volume is often missing. This module answers a simpler
question: how rare is this move? It reuses Layer 1 of the detector (`zscores.py`) without volume:

* z_ret (1-day return), z_ret5 (5-day return) and z_range (size of the day's range), each against
  the index's own previous 60 sessions, today excluded;
* z*, the most extreme of |z_ret|, |z_ret5| and the upward side of z_range;
* a pooled reference of z* over all stored indices up to the end of the training split. A day is
  UNUSUAL above the reference's 99th percentile and EXTREME above its 99.9th (config
  `index_alerts`).

Days close together are merged into one alert, dated at its most extreme day. The result says a move
was large *compared with the recent past*: in a calm market a 1.5% day can qualify.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Final

import numpy as np
import pandas as pd

from app.core.config import IndexAlertsConfig
from app.features.market_features import segment_ids
from app.manipulation.scoring import episodes
from app.manipulation.zscores import ZReference, extreme_z, zscores

VERSION: Final = "index-moves-1.0"
LEVELS: Final = ("UNUSUAL", "EXTREME")


def index_moves(bars: pd.DataFrame, lookback: int = 60) -> pd.DataFrame:
    """z-scores without volume, z* and the raw moves, one row per bar (same index as `bars`)."""
    z = zscores(bars, lookback).assign(z_vol=np.nan)  # volume plays no part
    seg = segment_ids(bars)
    c = bars["close"].astype("float64")
    by = c.groupby(seg)
    ret = np.log(c / by.shift(1))
    hv = {n: ret.groupby(seg).transform(lambda s, n=n: s.rolling(n).std()) for n in (10, 60)}
    return pd.DataFrame(
        {
            "date": bars["date"],
            "close": c,
            "z_ret": z["z_ret"],
            "z_ret5": z["z_ret5"],
            "z_range": z["z_range"],
            "z_star": extreme_z(z),
            "change_1d": c / by.shift(1) - 1,
            "change_5d": c / by.shift(5) - 1,
            "range_pct": (bars["high"] - bars["low"]) / c,
            "vol_expansion": hv[10] / hv[60],
        }
    )


@dataclass(frozen=True)
class IndexMoves:
    """Every index's moves and the z* cut-off of each level."""

    table: pd.DataFrame  # index_moves of every index, plus symbol
    reference: ZReference
    cuts: dict[str, float]

    @classmethod
    def fit(
        cls, bars: dict[str, pd.DataFrame], cfg: IndexAlertsConfig, until: object
    ) -> IndexMoves:
        """Raises ValueError with fewer than 100 reference days up to `until`."""
        if not bars:
            raise ValueError("no index has stored bars")
        table = pd.concat(
            [index_moves(b, cfg.lookback).assign(symbol=s) for s, b in sorted(bars.items())],
            ignore_index=True,
        )
        past = table.loc[pd.to_datetime(table["date"]) <= pd.Timestamp(until), "z_star"]
        ref = ZReference.fit(past.to_numpy())
        grid = np.linspace(0, 1, len(ref.quantiles))
        cuts = {
            level: float(np.interp(p, grid, ref.quantiles))
            for level, p in zip(LEVELS, (cfg.unusual, cfg.extreme), strict=True)
        }
        return cls(table, ref, cuts)

    def alerts(self, min_level: str = "UNUSUAL") -> list[dict[str, Any]]:
        """One alert per episode, newest first."""
        by_day = self.table.set_index(["symbol", "date"])
        # episodes start at UNUSUAL whatever the filter, so a filter never splits or redates one
        found = episodes(self.table, self.cuts["UNUSUAL"], score="z_star")
        out = []
        for e in found.itertuples():
            row = by_day.loc[(e.symbol, e.peak_date)]
            level = "EXTREME" if row["z_star"] >= self.cuts["EXTREME"] else "UNUSUAL"
            if LEVELS.index(level) < LEVELS.index(min_level):
                continue
            alert = {
                "symbol": e.symbol,
                "date": e.peak_date.date(),
                "level": level,
                "kind": kind(row),
                "percentile": float(self.reference.percentile([row["z_star"]])[0]),
                **{
                    k: _num(row[k])
                    for k in (
                        "change_1d",
                        "change_5d",
                        "range_pct",
                        "z_ret",
                        "z_ret5",
                        "z_range",
                        "vol_expansion",
                    )
                },
                "episode": {"start": e.start.date(), "end": e.end.date(), "days": int(e.days)},
            }
            alert["explanation"] = explain(alert)
            out.append(alert)
        return sorted(out, key=lambda a: (-a["date"].toordinal(), a["symbol"]))


def kind(row: pd.Series) -> str:
    """Which of the three signals was the most extreme, and its direction."""
    size = {
        "DAY": abs(row["z_ret"]),
        "FIVE_DAY": abs(row["z_ret5"]),
        "RANGE": row["z_range"],
    }
    top = max(size, key=lambda k: -np.inf if pd.isna(size[k]) else size[k])
    if top == "RANGE":
        return "WIDE_RANGE"
    change = row["change_1d"] if top == "DAY" else row["change_5d"]
    return f"{top}_{'FALL' if change < 0 else 'RISE'}"


def _num(v: float) -> float | None:
    return float(v) if math.isfinite(v) else None


def rarity(percentile: float) -> str:
    """'about 1 day in 250', from the share of reference days that were calmer."""
    if percentile >= 0.9995:  # the reference is stored in steps of 0.05%
        return "fewer than 1 day in 2,000"
    return f"about 1 day in {round(1 / (1 - percentile)):,}"


def explain(a: dict[str, Any]) -> str:
    """What the numbers did, in one or two sentences. Never a cause: prices do not show one."""
    what = {
        "DAY": lambda: f"{a['change_1d']:+.1%} in one day",
        "FIVE": lambda: f"{a['change_5d']:+.1%} over five sessions",
        "WIDE": lambda: f"a {a['range_pct']:.1%} gap between the day's high and low",
    }[a["kind"].split("_")[0]]()
    text = (
        f"{what[0].upper()}{what[1:]}. Against its own recent sessions, a move this unusual came "
        f"on {rarity(a['percentile'])} in the reference period."
    )
    if a["vol_expansion"] is not None and a["vol_expansion"] >= 1.5:
        text += f" 10-day volatility was {a['vol_expansion']:.1f}× its 60-day level."
    return text
