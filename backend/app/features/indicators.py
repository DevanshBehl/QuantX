"""Technical indicators, implemented in-house (plan §10.1).

Every function is **causal**: the value at row t uses only rows ≤ t, so truncating the input
never changes earlier outputs (tested). Rows before an indicator has enough history (its
*warm-up*) are NaN, never a guessed value.

Definitions follow the original sources:

* SMA: arithmetic mean of the last n closes.
* EMA: seeded with the SMA of the first n values, then
  ``EMA_t = EMA_{t-1} + α (x_t − EMA_{t-1})`` with ``α = 2 / (n + 1)``.
* RSI (Wilder 1978): average gain and loss over n periods, seeded with simple averages, then
  Wilder smoothing (``α = 1 / n``); ``RSI = 100 − 100 / (1 + avg_gain / avg_loss)``.
* MACD (Appel): EMA12 − EMA26; signal = EMA9 of MACD; histogram = MACD − signal.
* Bollinger Bands (2001): SMA20 ± 2 population standard deviations of the same 20 closes.
* ATR (Wilder 1978): true range = max(H − L, |H − C_prev|, |L − C_prev|), seeded with the mean
  of the first n true ranges, then Wilder smoothing.

Inputs must be contiguous bars without missing values (one asset, sorted by date). Gaps are
handled one level up, in feature engineering, using the AFTER_GAP flag from Module A.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

__all__ = [
    "sma",
    "ema",
    "wilder_smooth",
    "rsi",
    "macd",
    "bollinger",
    "true_range",
    "atr",
    "compute_indicators",
]


def _check(series: pd.Series, n: int) -> None:
    if n < 1:
        raise ValueError(f"window must be ≥ 1, got {n}")
    if series.isna().any():
        raise ValueError("indicator input contains NaN; drop or split the series at gaps first")


def sma(close: pd.Series, n: int) -> pd.Series:
    """Simple moving average; NaN for the first n − 1 rows."""
    _check(close, n)
    return close.rolling(n, min_periods=n).mean()


def _seeded_recursive_mean(x: pd.Series, n: int, alpha: float, first: int = 0) -> pd.Series:
    """y = SMA(x[first : first+n]) at row first+n−1, then y_t = y_{t−1} + α (x_t − y_{t−1}).

    Implemented by placing the seed in the series and letting pandas' recursive EWM (which
    starts at the first non-missing value) do the rest: identical to the textbook loop, but
    vectorized.
    """
    out = pd.Series(np.nan, index=x.index, dtype="float64")
    seed_at = first + n - 1
    if len(x) <= seed_at:
        return out
    staged = x.astype("float64").copy()
    staged.iloc[:seed_at] = np.nan
    staged.iloc[seed_at] = x.iloc[first : seed_at + 1].mean()
    return staged.ewm(alpha=alpha, adjust=False, ignore_na=True).mean()


def ema(close: pd.Series, n: int) -> pd.Series:
    """Exponential moving average seeded with SMA(n); NaN for the first n − 1 rows."""
    _check(close, n)
    return _seeded_recursive_mean(close, n, alpha=2 / (n + 1))


def wilder_smooth(x: pd.Series, n: int, first: int = 0) -> pd.Series:
    """Wilder's moving average (α = 1/n), seeded with the mean of n values starting at `first`."""
    return _seeded_recursive_mean(x, n, alpha=1 / n, first=first)


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    """Relative Strength Index in [0, 100]; NaN for the first n rows (n price changes needed).

    Edge cases: no losses in the window → 100; no gains → 0; no movement at all → 50 (neutral,
    rather than an arbitrary extreme).
    """
    _check(close, n)
    diff = close.diff()
    gain = diff.clip(lower=0.0)
    loss = (-diff).clip(lower=0.0)
    avg_gain = wilder_smooth(gain, n, first=1)  # row 0 has no change
    avg_loss = wilder_smooth(loss, n, first=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        value = 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)
    value = value.where(avg_loss > 0, 100.0)
    value = value.where((avg_gain > 0) | (avg_loss > 0), 50.0)
    return value.where(avg_gain.notna())


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    """Columns macd, macd_signal, macd_hist. The signal starts after slow + signal − 2 rows."""
    _check(close, slow)
    if fast >= slow:
        raise ValueError("fast window must be shorter than slow window")
    line = ema(close, fast) - ema(close, slow)
    sig = _seeded_recursive_mean(line, signal, alpha=2 / (signal + 1), first=slow - 1)
    return pd.DataFrame({"macd": line, "macd_signal": sig, "macd_hist": line - sig})


def bollinger(close: pd.Series, n: int = 20, k: float = 2.0) -> pd.DataFrame:
    """Columns bb_mid, bb_upper, bb_lower, bb_pctb, bb_width.

    Uses the population standard deviation (ddof = 0), as Bollinger specified. %b is where the
    close sits inside the band (0 = lower, 1 = upper, can go outside); width is band size relative
    to the middle. Both are scale-free. When the 20 closes are identical the band has zero
    width and %b is undefined (NaN).
    """
    _check(close, n)
    mid = sma(close, n)
    sd = close.rolling(n, min_periods=n).std(ddof=0)
    upper, lower = mid + k * sd, mid - k * sd
    span = (upper - lower).where(lambda s: s > 0)
    return pd.DataFrame(
        {
            "bb_mid": mid,
            "bb_upper": upper,
            "bb_lower": lower,
            "bb_pctb": (close - lower) / span,
            "bb_width": (upper - lower) / mid,
        }
    )


def true_range(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    """Largest of H − L, |H − C_prev|, |L − C_prev|. The first row has no C_prev: H − L."""
    prev = close.shift(1)
    ranges = pd.concat([high - low, (high - prev).abs(), (low - prev).abs()], axis=1)
    return ranges.max(axis=1, skipna=True)


def atr(high: pd.Series, low: pd.Series, close: pd.Series, n: int = 14) -> pd.Series:
    """Average True Range (Wilder); NaN for the first n − 1 rows. Always ≥ 0."""
    for s in (high, low, close):
        _check(s, n)
    return wilder_smooth(true_range(high, low, close), n)


def compute_indicators(bars: pd.DataFrame) -> pd.DataFrame:
    """All dashboard indicators for one asset (names match the API, plan §18.2 endpoint 7).

    `bars` needs columns high, low, close (contiguous, sorted). Returns a frame on the same
    index with: sma_20, sma_50, ema_12, ema_26, rsi_14, macd, macd_signal, macd_hist,
    bb_upper, bb_mid, bb_lower, bb_pctb, bb_width, atr_14.
    """
    c = bars["close"]
    out = pd.DataFrame(
        {
            "sma_20": sma(c, 20),
            "sma_50": sma(c, 50),
            "ema_12": ema(c, 12),
            "ema_26": ema(c, 26),
            "rsi_14": rsi(c, 14),
        },
        index=bars.index,
    )
    out = out.join(macd(c)).join(bollinger(c))
    out["atr_14"] = atr(bars["high"], bars["low"], c, 14)
    return out
