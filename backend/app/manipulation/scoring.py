"""The Suspicious Activity Score: the three detector layers combined into 0–100 (plan §12.3).

    SAS = 100 · clip(w_z · T(S_z) + w_r · S_r + w_if · T(S_if), 0, 1)

with the weights from `detector.weights` (default 0.35, 0.35, 0.30). S_z is Layer 1's
empirical percentile, S_r Layer 2's weighted share of rules fired, S_if Layer 3's percentile.

**Tail mapping T.** A percentile is 0.5 on a perfectly ordinary day, so using it directly would
give every day about 30 points. T keeps ordinary days low and rises only in the tail:

    T(p) = clip(−log10(1 − p) / 3, 0, 1)

1 day in 10 → 0.33, 1 in 100 → 0.67, 1 in 1,000 or rarer → 1; a median day → 0.10.
(decision D29)

**Missing layers.** S_z needs 60 bars of history; before that there is no score. S_if is missing
in years without an earlier Isolation Forest window (2010). Then the remaining weights are
rescaled to sum to 1, so the score stays on the same 0–100 scale (decision D30).

| Category | SAS | |
|---|---|---|
| LOW | 0–39 | low suspicion |
| MODERATE | 40–64 | moderate suspicion |
| HIGH | 65–84 | high suspicion |
| CRITICAL | 85–100 | critical anomaly |

(boundaries from `detector.categories`.)

**Pattern labels** for alerts: the Layer 2 labels (`PUMP_AND_DUMP_PATTERN`,
`PUMP_PHASE_SUSPECTED`) take precedence; otherwise `PRICE_VOLUME_DIVERGENCE` if R5 fired,
`VOLUME_ANOMALY` if R2 or R6 fired, else `NONE`.

**Episodes.** One event usually raises the score on several days in a row. For counting, days
at or above a threshold are merged into one *episode* when they are at most `merge_gap` bars
apart, so a ten-day rally counts as one alert, not ten.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

import numpy as np
import pandas as pd

from app.core.config import AppConfig, DetectorConfig
from app.features.market_features import asset_features
from app.manipulation.isolation_forest import IF_INPUTS, IsolationLayer, fit_yearly, score_with
from app.manipulation.rules import PUMP_AND_DUMP, PUMP_PHASE, RULES, rules
from app.manipulation.zscores import SIGNALS, ZReference, fit_reference, layer1

DETECTOR_VERSION: Final = "detector-1.0"
CATEGORIES: Final = ("LOW", "MODERATE", "HIGH", "CRITICAL")
PATTERNS: Final = (
    "NONE",
    PUMP_PHASE,
    PUMP_AND_DUMP,
    "VOLUME_ANOMALY",
    "PRICE_VOLUME_DIVERGENCE",
)
MERGE_GAP: Final = 5
TAIL_DECADES: Final = 3.0  # T reaches 1 at the 1-in-10^3 level


def tail(p: pd.Series | np.ndarray) -> np.ndarray:
    """T(p) = clip(−log10(1 − p) / 3, 0, 1); NaN stays NaN."""
    arr = np.asarray(p, dtype="float64")
    with np.errstate(divide="ignore"):
        t = -np.log10(np.clip(1 - arr, 0, 1)) / TAIL_DECADES
    return np.where(np.isnan(arr), np.nan, np.clip(t, 0, 1))


def combine(
    s_z: pd.Series, s_r: pd.Series, s_if: pd.Series, weights: tuple[float, float, float]
) -> pd.Series:
    """SAS from three components already on [0, 1] (S_z and S_if after the tail mapping).
    Missing S_if → its weight is shared by the others."""
    w = np.array(weights, dtype="float64")
    parts = np.column_stack([s_z, s_r, s_if]).astype("float64")
    present = ~np.isnan(parts)
    total_w = (present * w).sum(axis=1)
    weighted = np.nansum(parts * w, axis=1)
    score = np.where(total_w > 0, weighted / np.where(total_w > 0, total_w, 1), np.nan)
    score = 100 * np.clip(score, 0, 1)
    score[np.isnan(parts[:, 0])] = np.nan  # no Layer 1 baseline yet → no score
    return pd.Series(score, index=s_z.index, name="sas")


def categorize(score: pd.Series | np.ndarray, cuts: list[float] | tuple[float, ...]) -> pd.Series:
    """LOW / MODERATE / HIGH / CRITICAL (None where there is no score)."""
    values = np.asarray(score, dtype="float64")
    idx = np.searchsorted(np.asarray(cuts, dtype="float64"), values, side="right")
    labels = np.array(CATEGORIES, dtype=object)[np.minimum(idx, len(CATEGORIES) - 1)]
    labels[np.isnan(values)] = None
    index = score.index if isinstance(score, pd.Series) else None
    return pd.Series(labels, index=index, name="category", dtype="object")


def pattern_label(r: pd.DataFrame) -> pd.Series:
    out = pd.Series("NONE", index=r.index, dtype="object")
    out[r["R2"] | r["R6"]] = "VOLUME_ANOMALY"
    out[r["R5"]] = "PRICE_VOLUME_DIVERGENCE"
    has = r["pattern"].notna()
    out[has] = r.loc[has, "pattern"]
    return out


@dataclass
class Detector:
    """A fitted detector: Layer 1's reference distribution and Layer 3's yearly forests."""

    cfg: DetectorConfig
    z_reference: ZReference
    forests: dict[int, IsolationLayer]
    reference_until: pd.Timestamp

    @classmethod
    def fit(
        cls, bars: dict[str, pd.DataFrame], cfg: AppConfig, seed: int | None = None
    ) -> Detector:
        """Fit on real data: the z* reference up to the end of the training split, and one
        Isolation Forest per year on the previous `iforest_window_years` years."""
        d = cfg.detector
        until = pd.Timestamp(cfg.splits.train_end)
        reference = fit_reference(bars, until, d.lookback)
        pooled = pd.concat(
            [_if_inputs(b, d.lookback).assign(date=b["date"].to_numpy()) for b in bars.values()],
            ignore_index=True,
        )
        forests = fit_yearly(
            pooled, d.iforest_window_years, cfg.models.seed if seed is None else seed
        )
        return cls(d, reference, forests, until)

    def score(self, bars: pd.DataFrame) -> pd.DataFrame:
        """Every layer and the SAS for one asset's bars (same index as `bars`)."""
        lb = self.cfg.lookback
        z = layer1(bars, lb, reference=self.z_reference)
        r = rules(bars, lb)
        inputs = _if_inputs(bars, lb, z).assign(date=bars["date"].to_numpy())
        iso = score_with(self.forests, inputs)
        w = self.cfg.weights
        out = pd.concat(
            [
                bars[["date"]],
                z,
                r,
                inputs[["vol_ratio_20", "vol_ratio_10_60", "hl_range"]],
                iso[["if_score", "s_if"]],
            ],
            axis=1,
        )
        out["t_z"] = tail(out["s_z"])
        out["t_if"] = tail(out["s_if"])
        out["sas"] = combine(out["t_z"], out["s_r"], out["t_if"], (w.z, w.rules, w.iforest))
        out["category"] = categorize(out["sas"], self.cfg.categories)
        out["pattern_label"] = pattern_label(r)
        return out

    def score_all(self, bars: dict[str, pd.DataFrame]) -> pd.DataFrame:
        parts = [self.score(b).assign(symbol=s) for s, b in sorted(bars.items())]
        return pd.concat(parts, ignore_index=True)


def _if_inputs(bars: pd.DataFrame, lookback: int, z: pd.DataFrame | None = None) -> pd.DataFrame:
    """The 9 Isolation Forest inputs for one asset."""
    from app.manipulation.zscores import zscores

    z = z if z is not None else zscores(bars, lookback)
    f = asset_features(bars)
    return pd.concat([z[list(SIGNALS)], f], axis=1).loc[:, list(IF_INPUTS)]


def episodes(
    table: pd.DataFrame, threshold: float, score: str = "sas", merge_gap: int = MERGE_GAP
) -> pd.DataFrame:
    """Runs of days with `score` ≥ threshold, per symbol, merged across gaps ≤ merge_gap bars.

    `table` needs symbol, date and the score column, one row per bar in date order per symbol.
    Returns symbol, start, end, peak_date, peak, days (days at or above the threshold)."""
    rows: list[dict[str, Any]] = []
    for symbol, g in table.groupby("symbol", sort=True):
        g = g.sort_values("date")
        pos = np.flatnonzero((g[score] >= threshold).to_numpy())
        if not len(pos):
            continue
        breaks = np.flatnonzero(np.diff(pos) > merge_gap)
        for chunk in np.split(pos, breaks + 1):
            part = g.iloc[chunk]
            peak = part[score].idxmax()
            rows.append(
                {
                    "symbol": symbol,
                    "start": part["date"].iloc[0],
                    "end": part["date"].iloc[-1],
                    "peak_date": part.at[peak, "date"],
                    "peak": float(part.at[peak, score]),
                    "days": len(part),
                }
            )
    return pd.DataFrame(rows, columns=["symbol", "start", "end", "peak_date", "peak", "days"])


def rules_fired(row: pd.Series) -> list[str]:
    return [r for r in RULES if bool(row.get(r, False))]
