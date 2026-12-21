"""Detector Layer 1: how unusual is today, compared with the asset's own recent past? (plan §12.2)

Four signals per bar, each turned into a z-score against the previous `lookback` bars (60 by
default). **The current bar is not in its own baseline**, so a spike cannot dilute itself.

| Signal | Raw value |
|---|---|
| `z_ret` | 1-day log return |
| `z_vol` | ln(volume); zero-volume days are left out |
| `z_range` | ln((high − low) / close), the log of the day's range |
| `z_ret5` | 5-day log return (a run-up) |

**Robust z-scores (default).** Returns and volume have fat tails (EDA §2): a few extreme days
inflate the mean and standard deviation, which then hides the next extreme day. So the baseline
is the median, and the spread is the median absolute deviation (MAD):

    z = 0.6745 · (x − median) / MAD

0.6745 makes this comparable to an ordinary z-score for normal data. When more than half of the
window is identical (MAD = 0) the mean absolute deviation is used instead
(z = 0.7979 · (x − median) / meanAD); if that is 0 too, the window is flat and z is missing.
The classic mean / standard-deviation version is available for comparison (`method="classic"`).

**S_z**, Layer 1's contribution to the Suspicious Activity Score (§12.3), is 2·Φ(z*) − 1, where
z* is the most extreme of: |z_ret|, |z_ret5|, and the upward side of z_vol and z_range (unusually
*low* volume or range is not suspicious). S_z = 0 for an ordinary day and approaches 1 as z*
grows: z* = 2 gives 0.95, z* = 3 gives 0.997.

**Why log range.** The plan scores (H − L)/C directly. That ratio is strongly right-skewed (it
cannot go below 0 but has a long upper tail), so a symmetric median/MAD baseline flags it about
4× as often as the other signals on real data. Its logarithm is close to symmetric, which is
also why volume is scored in logs (decision D20).

**Mapping z* to S_z.** Two choices:

* `normal` (plan §12.3): S_z = 2·Φ(z*) − 1. This assumes normal tails. On real data each signal
  reaches |z| ≥ 3 on 1–4% of days instead of 0.27%, and the maximum of four signals even more
  often, so this S_z is ≥ 0.95 on about a quarter of all days.
* `empirical` (default): S_z = the share of reference days (all assets, training period) whose
  z* is lower. S_z = 0.99 then means "more extreme than 99% of ordinary history", whatever the
  shape of the tails. Fitted once, like the Isolation Forest's percentile in Layer 3
  (decision D21).

Like the model features, everything is causal and computed per gap segment. With 0 < low ≤ high
the log range is finite except on days where high = low (range 0), which are left out.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from typing import Final, Literal

import numpy as np
import numpy.typing as npt
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view
from scipy.stats import norm

from app.features.market_features import segment_ids

SIGNALS: Final = ("z_ret", "z_vol", "z_range", "z_ret5")
MAD_SCALE: Final = 0.6745  # Φ⁻¹(0.75): MAD → standard deviation for normal data
MEAN_AD_SCALE: Final = 0.7979  # √(2/π): mean absolute deviation → standard deviation
MIN_FRACTION: Final = 0.8  # a baseline needs ≥ 80% of the lookback window present

Method = Literal["robust", "classic"]


def trailing_z(
    x: npt.ArrayLike, lookback: int = 60, method: Method = "robust"
) -> npt.NDArray[np.float64]:
    """z-score of x[t] against x[t − lookback : t] (current bar excluded). NaN values in the
    window are skipped; fewer than 80% of the window present gives NaN."""
    if lookback < 2:
        raise ValueError("lookback must be ≥ 2")
    values = np.asarray(x, dtype="float64")
    n = len(values)
    if n == 0:
        return np.empty(0)
    padded = np.concatenate([np.full(lookback, np.nan), values])
    windows = sliding_window_view(padded, lookback)[:n]  # row t = values[t-lookback : t]
    present = (~np.isnan(windows)).sum(axis=1)
    enough = present >= max(2, int(np.ceil(MIN_FRACTION * lookback)))

    z = np.full(n, np.nan)
    if not enough.any():
        return z
    w, cur = windows[enough], values[enough]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        if method == "robust":
            center = np.nanmedian(w, axis=1)
            dev = np.abs(w - center[:, None])
            mad = np.nanmedian(dev, axis=1)
            mean_ad = np.nanmean(dev, axis=1)
            out = np.where(
                mad > 0,
                MAD_SCALE * (cur - center) / np.where(mad > 0, mad, 1.0),
                np.where(
                    mean_ad > 0,
                    MEAN_AD_SCALE * (cur - center) / np.where(mean_ad > 0, mean_ad, 1.0),
                    np.nan,
                ),
            )
        elif method == "classic":
            center = np.nanmean(w, axis=1)
            sd = np.nanstd(w, axis=1, ddof=1)
            out = np.where(sd > 0, (cur - center) / np.where(sd > 0, sd, 1.0), np.nan)
        else:
            raise ValueError(f"unknown method {method!r}")
    z[enough] = out
    return z


def zscores(bars: pd.DataFrame, lookback: int = 60, method: Method = "robust") -> pd.DataFrame:
    """The four Layer-1 z-scores for one asset's bars (sorted; open/high/low/close/volume,
    optional quality_flags). Same index as `bars`."""
    parts = [
        _segment_z(seg, lookback, method) for _, seg in bars.groupby(segment_ids(bars), sort=True)
    ]
    if not parts:
        return pd.DataFrame(columns=list(SIGNALS), index=bars.index, dtype="float64")
    return pd.concat(parts).loc[bars.index, list(SIGNALS)]


def _segment_z(b: pd.DataFrame, lookback: int, method: Method) -> pd.DataFrame:
    c = b["close"].astype("float64")
    v = b["volume"].astype("float64")
    raw = {
        "z_ret": np.log(c / c.shift(1)),
        "z_vol": np.log(v.where(v > 0)),
        "z_range": np.log(((b["high"] - b["low"]) / c).where(b["high"] > b["low"])),
        "z_ret5": np.log(c / c.shift(5)),
    }
    return pd.DataFrame(
        {k: trailing_z(s.to_numpy(), lookback, method) for k, s in raw.items()}, index=b.index
    )


def extreme_z(z: pd.DataFrame) -> pd.Series:
    """z* per bar: max of |z_ret|, |z_ret5|, z_vol⁺, z_range⁺ (missing signals are skipped)."""
    parts = pd.concat(
        [
            z["z_ret"].abs(),
            z["z_ret5"].abs(),
            z["z_vol"].clip(lower=0),
            z["z_range"].clip(lower=0),
        ],
        axis=1,
    )
    return parts.max(axis=1, skipna=True)


@dataclass(frozen=True)
class ZReference:
    """The distribution of z* on reference days, stored as REFERENCE_POINTS quantiles."""

    quantiles: npt.NDArray[np.float64]
    n: int

    @classmethod
    def fit(cls, z_star: npt.ArrayLike) -> ZReference:
        values = np.asarray(z_star, dtype="float64")
        values = values[np.isfinite(values)]
        if len(values) < 100:
            raise ValueError("a z* reference needs at least 100 values")
        return cls(np.quantile(values, np.linspace(0, 1, REFERENCE_POINTS)), len(values))

    def percentile(self, z_star: npt.ArrayLike) -> npt.NDArray[np.float64]:
        """Share of reference days with a lower z* (0 to 1, interpolated; NaN stays NaN)."""
        x = np.asarray(z_star, dtype="float64")
        grid = np.linspace(0, 1, REFERENCE_POINTS)
        # equal quantiles (many ties at 0) map to their highest probability
        q, last = np.unique(self.quantiles[::-1], return_index=True)
        p = grid[::-1][last]
        return np.where(np.isnan(x), np.nan, np.interp(x, q, p, left=0.0, right=1.0))


REFERENCE_POINTS: Final = 2001  # quantile resolution 0.05%


def z_component(z: pd.DataFrame, reference: ZReference | None = None) -> pd.Series:
    """S_z ∈ [0, 1]: the percentile of z* in `reference`, or 2·Φ(z*) − 1 without one."""
    z_star = extreme_z(z)
    if reference is None:
        values = 2 * norm.cdf(z_star.to_numpy()) - 1
    else:
        values = reference.percentile(z_star.to_numpy())
    return pd.Series(values, index=z.index, name="s_z").where(z_star.notna())


def layer1(
    bars: pd.DataFrame,
    lookback: int = 60,
    method: Method = "robust",
    reference: ZReference | None = None,
) -> pd.DataFrame:
    """z-scores, z* and S_z for one asset."""
    z = zscores(bars, lookback, method)
    return z.assign(z_star=extreme_z(z), s_z=z_component(z, reference))


def fit_reference(
    bars: dict[str, pd.DataFrame], until: object, lookback: int = 60, method: Method = "robust"
) -> ZReference:
    """Pool z* over every asset for dates up to `until` (e.g. the end of the training split)."""
    pooled = []
    for b in bars.values():
        z_star = extreme_z(zscores(b, lookback, method))
        pooled.append(z_star[pd.to_datetime(b["date"]) <= pd.Timestamp(until)].to_numpy())
    return ZReference.fit(np.concatenate(pooled) if pooled else np.empty(0))
