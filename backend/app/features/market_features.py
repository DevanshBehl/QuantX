"""Model features for one asset (plan §10.2), plus market context from the benchmark.

Every feature is **scale-free**: a ratio, return or z-score, never a raw price or share count.
That is what lets one pooled model learn from a $5 stock and a $500 ETF at once (and the tests
check it: multiplying all prices, or all volumes, by a constant changes nothing).

Every feature is **causal**: the value on day t uses only bars up to t.

**Gaps.** Bars carrying the AFTER_GAP flag start a new *segment*. Features are computed per
segment, so no rolling window ever spans a long data gap: after a gap the warm-up starts again
and the affected values are NaN, as the plan requires.
"""

from __future__ import annotations

from typing import Final

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from app.data.types import QualityFlag
from app.features import indicators as ind

ANNUALIZE: Final = np.sqrt(252)  # per-bar volatility × √252, the same constant for every asset
VOLUME_EPS: Final = 1.0  # keeps ln(V_t / V_{t-1}) finite next to a zero-volume day

ASSET_FEATURES: Final = (
    # trend
    "sma_ratio_10", "sma_ratio_20", "sma_ratio_50", "ema_ratio_12", "ema_ratio_26",
    "sma_20_50_cross",
    # momentum
    "rsi_14", "macd_hist_norm", "mom_5", "mom_10", "mom_20",
    # volatility
    "bb_pctb", "bb_width", "atr_pct_14", "hv_10", "hv_20", "hv_60", "vol_ratio_10_60",
    # returns
    "logret_1", "ret_5", "ret_10", "ret_20",
    # range
    "hl_range", "gap",
    # volume
    "vol_chg_1", "vol_ratio_20", "vol_ratio_60", "vol_z_20",
    # price-volume
    "pv_corr_20", "obv_slope_20",
)  # fmt: skip
MARKET_FEATURES: Final = ("spy_ret_5", "spy_hv_20")
FEATURE_COLUMNS: Final = ASSET_FEATURES + MARKET_FEATURES

# Bars before every asset feature can exist (hv_60 needs 60 returns, i.e. 61 bars).
WARM_UP: Final = 60


def segment_ids(bars: pd.DataFrame) -> pd.Series:
    """0, 0, …, 1, 1, …: a new segment starts at every bar flagged AFTER_GAP."""
    if "quality_flags" not in bars:
        return pd.Series(0, index=bars.index)
    starts = (bars["quality_flags"].astype("int64") & int(QualityFlag.AFTER_GAP)) > 0
    return starts.cumsum()


def asset_features(bars: pd.DataFrame) -> pd.DataFrame:
    """ASSET_FEATURES for one asset's bars (sorted by date; columns open/high/low/close/volume,
    optional quality_flags). Returns a frame on the same index."""
    parts = [_segment_features(seg) for _, seg in bars.groupby(segment_ids(bars), sort=True)]
    if not parts:
        return pd.DataFrame(columns=list(ASSET_FEATURES), index=bars.index, dtype="float64")
    return pd.concat(parts).loc[bars.index, list(ASSET_FEATURES)]


def _segment_features(b: pd.DataFrame) -> pd.DataFrame:
    o, h, lo, c = (b[k].astype("float64") for k in ("open", "high", "low", "close"))
    v = b["volume"].astype("float64")
    f = pd.DataFrame(index=b.index)
    logret = np.log(c / c.shift(1))

    # trend: distance of the close from its averages
    sma10, sma20, sma50 = (ind.sma(c, n) for n in (10, 20, 50))
    f["sma_ratio_10"] = c / sma10 - 1
    f["sma_ratio_20"] = c / sma20 - 1
    f["sma_ratio_50"] = c / sma50 - 1
    f["ema_ratio_12"] = c / ind.ema(c, 12) - 1
    f["ema_ratio_26"] = c / ind.ema(c, 26) - 1
    f["sma_20_50_cross"] = sma20 / sma50 - 1

    # momentum
    f["rsi_14"] = ind.rsi(c, 14) / 100
    f["macd_hist_norm"] = ind.macd(c)["macd_hist"] / c
    for n in (5, 10, 20):
        f[f"mom_{n}"] = c / c.shift(n) - 1

    # volatility
    bb = ind.bollinger(c)
    f["bb_pctb"] = bb["bb_pctb"]
    f["bb_width"] = bb["bb_width"]
    f["atr_pct_14"] = ind.atr(h, lo, c, 14) / c
    for n in (10, 20, 60):
        f[f"hv_{n}"] = logret.rolling(n, min_periods=n).std() * ANNUALIZE
    f["vol_ratio_10_60"] = f["hv_10"] / f["hv_60"]

    # returns (log returns add up: ret_n = ln(C_t / C_{t-n}))
    f["logret_1"] = logret
    for n in (5, 10, 20):
        f[f"ret_{n}"] = logret.rolling(n, min_periods=n).sum()

    # range
    f["hl_range"] = (h - lo) / c
    f["gap"] = o / c.shift(1) - 1

    # volume. Zero-volume days are excluded from baselines (treated as missing there).
    v_clean = v.where(v > 0)
    log_v = np.log(v_clean)
    # exact log ratio when both volumes are positive (scale-free); ε only around a zero volume
    v_prev = v.shift(1)
    both = (v > 0) & (v_prev > 0)
    f["vol_chg_1"] = np.log((v / v_prev).where(both)).fillna(
        np.log((v + VOLUME_EPS) / (v_prev + VOLUME_EPS))
    )
    for n in (20, 60):
        f[f"vol_ratio_{n}"] = v / v_clean.rolling(n, min_periods=int(0.8 * n)).mean()
    mu = log_v.rolling(20, min_periods=16).mean()
    sd = log_v.rolling(20, min_periods=16).std()
    f["vol_z_20"] = (log_v - mu) / sd.where(sd > 0)

    # price-volume
    f["pv_corr_20"] = logret.rolling(20, min_periods=20).corr(f["vol_chg_1"])
    f["obv_slope_20"] = _obv_slope(c, v, v_clean, 20)
    return f.replace([np.inf, -np.inf], np.nan)


def _obv_slope(c: pd.Series, v: pd.Series, v_clean: pd.Series, n: int) -> pd.Series:
    """Least-squares slope of On-Balance Volume over the last n bars, divided by the average
    volume of those bars. OBV adds the day's volume on up days and subtracts it on down days, so
    a positive slope means volume has been concentrated on rising days. The slope only depends
    on the moves inside the window, so it does not matter where the series started."""
    obv = (np.sign(c.diff()).fillna(0.0) * v).cumsum()
    out = np.full(len(c), np.nan)
    if len(c) >= n:
        x = np.arange(n) - (n - 1) / 2
        weights = x / (x**2).sum()
        out[n - 1 :] = sliding_window_view(obv.to_numpy(), n) @ weights
    mean_v = v_clean.rolling(n, min_periods=int(0.8 * n)).mean()
    return pd.Series(out, index=c.index) / mean_v


def market_context(benchmark_bars: pd.DataFrame) -> pd.DataFrame:
    """Benchmark (SPY) context by date: 5-day log return and 20-day volatility."""
    feats = asset_features(benchmark_bars)
    return pd.DataFrame(
        {
            "date": benchmark_bars["date"].to_numpy(),
            "spy_ret_5": feats["ret_5"].to_numpy(),
            "spy_hv_20": feats["hv_20"].to_numpy(),
        }
    )


# For global assets, a US session older than this many calendar days is too stale to be "the last
# US close" (long holidays fit inside it).
MAX_CONTEXT_AGE: Final = 7


def attach_market_context(
    dates: pd.Series, context: pd.DataFrame, before_us_close: bool = False
) -> pd.DataFrame:
    """For each date, the latest benchmark values dated on or before it (an as-of join).

    Stocks share SPY's calendar, so this is an exact date match. Crypto also trades on weekends
    and holidays; those days get the last SPY values available (e.g. Friday's on a Saturday).
    This is causal: SPY's close is final at 16:00 New York, before a crypto UTC day ends.

    `before_us_close`: the asset's market closes before New York does on the same date (India,
    Europe, Asia). SPY's value of that date would be the future, so only earlier dates are used.
    """
    left = pd.DataFrame({"date": pd.to_datetime(dates).to_numpy(), "_pos": np.arange(len(dates))})
    merged = pd.merge_asof(
        left.sort_values("date"),
        context.sort_values("date"),
        on="date",
        direction="backward",
        allow_exact_matches=not before_us_close,
        tolerance=pd.Timedelta(days=MAX_CONTEXT_AGE) if before_us_close else None,
    ).sort_values("_pos")
    return pd.DataFrame({k: merged[k].to_numpy() for k in MARKET_FEATURES}, index=dates.index)
