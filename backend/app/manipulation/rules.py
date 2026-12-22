"""Detector Layer 2: pump-and-dump pattern rules R1–R6 on daily bars (plan §12.2).

| Rule | Fires on bar t when |
|---|---|
| R1 sudden rise | for some k = 1…5: ln(C_t / C_{t−k}) ≥ max(ln 1.15, 3·σ60·√k) |
| R2 volume spike | V_t / median(V over the previous 60 bars) ≥ 3 |
| R3 volatility expansion | hv10 / hv60 ≥ 2 |
| R4 rapid reversal | a run-up that fired R1 at bar s ≤ 10 bars ago has given back ≥ 50%:
  (peak − C_t) ≥ 0.5 · (peak − base) |
| R5 price-volume divergence | volume ratio ≥ 3 with abs(ln return) < 0.5·σ60, or
  abs(z_ret) ≥ 3 with volume ratio < 1 |
| R6 persistence | z_vol ≥ 2 on at least 3 of the last 5 bars (t included) |

σ60 is the standard deviation of the previous 60 daily log returns (today excluded, like the
Layer 1 baselines). In R4, *base* is the lowest close of the 5 bars before s and *peak* the
highest close from s to t, so the reversal is measured against the actual run-up.

**Pattern labels**

* `PUMP_PHASE_SUSPECTED`: R1, R2 and R3 on the same bar.
* `PUMP_AND_DUMP_PATTERN`: R4 fires for a run-up whose R1 bar s also had a volume spike (R2)
  on s or one of the 4 bars before it. The label is put on the bar where the reversal is
  observed. That is the earliest bar on which it is known, so no future data is used.

**S_r**, Layer 2's share of the final score, is the weighted share of rules that fired:
R1 0.20, R2 0.20, R3 0.15, R4 0.25, R5 0.10, R6 0.10 (weights sum to 1).

All rules are causal, scale-free, and computed per gap segment.
"""

from __future__ import annotations

from typing import Final

import numpy as np
import pandas as pd

from app.features.market_features import ANNUALIZE, segment_ids
from app.manipulation.zscores import trailing_z

RULES: Final = ("R1", "R2", "R3", "R4", "R5", "R6")
RULE_WEIGHTS: Final = {"R1": 0.20, "R2": 0.20, "R3": 0.15, "R4": 0.25, "R5": 0.10, "R6": 0.10}
RULE_NAMES: Final = {
    "R1": "sudden price increase",
    "R2": "volume spike",
    "R3": "volatility expansion",
    "R4": "rapid reversal",
    "R5": "price-volume divergence",
    "R6": "persistent abnormal volume",
}
PUMP_PHASE: Final = "PUMP_PHASE_SUSPECTED"
PUMP_AND_DUMP: Final = "PUMP_AND_DUMP_PATTERN"

# Defaults from plan §12.2
RUNUP_MIN: Final = np.log(1.15)
RUNUP_SIGMAS: Final = 3.0
MAX_K: Final = 5
VOLUME_SPIKE: Final = 3.0
VOL_EXPANSION: Final = 2.0
REVERSAL_SHARE: Final = 0.5
REVERSAL_WINDOW: Final = 10
QUIET_SIGMAS: Final = 0.5
PRICE_Z: Final = 3.0
PERSIST_Z: Final = 2.0
PERSIST_COUNT: Final = 3
PERSIST_WINDOW: Final = 5
SPIKE_LOOKBACK: Final = 4  # R2 may fire on the R1 bar or up to 4 bars before it

OUTPUT_COLUMNS: Final = (
    *RULES,
    "s_r",
    "pattern",
    "vol_ratio",
    "sigma60",
    "run_up_pct",
    "reversal_pct",
)


def rules(bars: pd.DataFrame, lookback: int = 60) -> pd.DataFrame:
    """R1–R6, S_r, pattern label and supporting values for one asset's bars (sorted; columns
    date/open/high/low/close/volume, optional quality_flags). Same index as `bars`."""
    parts = [_segment_rules(seg, lookback) for _, seg in bars.groupby(segment_ids(bars))]
    if not parts:
        return pd.DataFrame(columns=list(OUTPUT_COLUMNS), index=bars.index)
    return pd.concat(parts).loc[bars.index, list(OUTPUT_COLUMNS)]


def _trailing(s: pd.Series, n: int, how: str) -> pd.Series:
    """Rolling statistic of the previous n values (today excluded), ≥ 80% of them present."""
    roll = s.shift(1).rolling(n, min_periods=int(np.ceil(0.8 * n)))
    return roll.median() if how == "median" else roll.std()


def _segment_rules(b: pd.DataFrame, lookback: int) -> pd.DataFrame:
    c = b["close"].astype("float64").to_numpy()
    close = pd.Series(c, index=b.index)
    v = b["volume"].astype("float64")
    logret = np.log(close / close.shift(1))
    sigma = _trailing(logret, lookback, "std")
    vol_ratio = v / _trailing(v.where(v > 0), lookback, "median")
    z_ret = pd.Series(trailing_z(logret.to_numpy(), lookback), index=b.index)
    z_vol = pd.Series(trailing_z(np.log(v.where(v > 0)).to_numpy(), lookback), index=b.index)
    hv10 = logret.rolling(10, min_periods=10).std() * ANNUALIZE
    hv60 = logret.rolling(60, min_periods=60).std() * ANNUALIZE

    out = pd.DataFrame(index=b.index)
    r1 = pd.Series(False, index=b.index)
    for k in range(1, MAX_K + 1):
        ret_k = np.log(close / close.shift(k))
        r1 |= (ret_k >= np.maximum(RUNUP_MIN, RUNUP_SIGMAS * sigma * np.sqrt(k))).fillna(False)
    out["R1"] = r1
    out["R2"] = (vol_ratio >= VOLUME_SPIKE).fillna(False)
    out["R3"] = (hv10 / hv60 >= VOL_EXPANSION).fillna(False)
    quiet = (vol_ratio >= VOLUME_SPIKE) & (logret.abs() < QUIET_SIGMAS * sigma)
    unconfirmed = (z_ret.abs() >= PRICE_Z) & (vol_ratio < 1)
    out["R5"] = (quiet | unconfirmed).fillna(False)
    high_vol = (z_vol >= PERSIST_Z).astype("float64")
    out["R6"] = high_vol.rolling(PERSIST_WINDOW, min_periods=1).sum() >= PERSIST_COUNT

    r4, pump_dump, run_up, reversal = _reversals(c, out["R1"].to_numpy(), out["R2"].to_numpy())
    out["R4"] = r4
    out["run_up_pct"] = run_up
    out["reversal_pct"] = reversal

    out["s_r"] = sum(out[r].astype("float64") * w for r, w in RULE_WEIGHTS.items())
    pattern = pd.Series(None, index=b.index, dtype="object")
    pattern[out["R1"] & out["R2"] & out["R3"]] = PUMP_PHASE
    pattern[pump_dump] = PUMP_AND_DUMP  # the confirmed pattern takes precedence
    out["pattern"] = pattern
    out["vol_ratio"] = vol_ratio
    out["sigma60"] = sigma
    return out


def _reversals(
    c: np.ndarray, r1: np.ndarray, r2: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """R4 per bar, whether it completes a pump-and-dump, and the run-up / reversal sizes.

    For every R1 bar s (rare), follow the next REVERSAL_WINDOW bars. Only closes up to the bar
    being judged are used, so each value is known on that bar."""
    n = len(c)
    r4 = np.zeros(n, dtype=bool)
    pump_dump = np.zeros(n, dtype=bool)
    run_up = np.full(n, np.nan)
    reversal = np.full(n, np.nan)
    for s in (int(i) for i in np.flatnonzero(r1)):
        if s < MAX_K:
            continue
        base = c[s - MAX_K : s].min()
        spiked = bool(r2[max(0, s - SPIKE_LOOKBACK) : s + 1].any())
        peak = c[s]
        for t in range(s + 1, min(n, s + REVERSAL_WINDOW + 1)):
            peak = max(peak, c[t])
            gain = peak - base
            if gain <= 0:
                continue
            given_back = (peak - c[t]) / gain
            if given_back >= REVERSAL_SHARE:
                r4[t] = True
                pump_dump[t] |= spiked
                if np.isnan(reversal[t]) or given_back > reversal[t]:
                    run_up[t] = peak / base - 1
                    reversal[t] = given_back
    return r4, pump_dump, run_up, reversal


def rules_fired(row: pd.Series) -> list[str]:
    """Names of the rules that fired on one output row, e.g. ['R1', 'R2']."""
    return [r for r in RULES if bool(row[r])]
