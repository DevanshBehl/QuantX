"""Cleaning and validation rules for daily bars (plan §8, Module A).

One function, `clean_bars`, used for every provider. Two kinds of outcome per row:

* **Rejected** (never stored): bar not final yet (session still open, or future), missing
  close, missing open/high/low, impossible OHLC (non-positive price, high below open/close, low
  above open/close), negative or missing volume, a few bars at a wrong price
  scale. Rejected rows are counted, not repaired: prices are never synthesized.
* **Kept but flagged** (QualityFlag bitmask): zero volume, extreme one-day return, first bar
  after a long calendar gap. Extreme moves are deliberately *kept*: they are exactly what the
  anomaly detector (Module B) exists to examine, so cleaning must not delete them.

Prices are never forward-filled across gaps.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from app.data.types import OHLCV_COLUMNS, AssetType, CleaningStats, QualityFlag

# Adjusted prices are multiplied by float factors, so a genuine bar can show e.g. close a few
# billionths above high. Violations smaller than this relative tolerance are rounding noise.
REL_TOL = 1e-6
# |ln(C_t / C_{t-1})| above this is flagged for review (about a 39% fall or 65% rise).
EXTREME_LOG_RETURN = 0.5
# Yahoo sometimes quotes a few bars around a split at the wrong scale (NIFTYBEES.NS, 19-20 Dec 2019:
# 129 → 13 → 130). A jump of at least GLITCH_FACTOR that returns to within GLITCH_RETURN of the old
# price after at most GLITCH_BARS bars is such an error, not a market move.
GLITCH_FACTOR = 5.0
GLITCH_RETURN = 0.25
GLITCH_BARS = 5


@dataclass
class CleanResult:
    bars: pd.DataFrame  # OHLCV_COLUMNS + quality_flags, sorted, unique dates
    stats: CleaningStats


def clean_bars(
    df: pd.DataFrame,
    asset_type: AssetType,
    max_gap_days: int = 5,
    cutoff: date | None = None,
) -> CleanResult:
    """Validate and flag a canonical OHLCV frame (output of normalize.to_canonical).

    `cutoff` is the last session whose bar is final (see sessions.last_complete_session);
    later bars are rejected. Defaults to today, which only rejects future dates.
    """
    stats = CleaningStats(rows_in=len(df))
    cutoff = cutoff or date.today()
    out = df.loc[:, list(OHLCV_COLUMNS)].copy()

    # 1. Not final: today's bar while the market is open is still changing; future bars are bogus.
    late = out["date"] > pd.Timestamp(cutoff)
    stats.not_final = int(late.sum())
    out = out.loc[~late]

    # 2. Duplicates: keep the last fetched row per date (providers append corrections).
    dup = out.duplicated(subset="date", keep="last")
    stats.duplicates = int(dup.sum())
    out = out.loc[~dup]

    # 3. Missing prices are dropped, never synthesized.
    no_close = out["close"].isna()
    stats.missing_close = int(no_close.sum())
    out = out.loc[~no_close]
    no_ohl = out[["open", "high", "low"]].isna().any(axis=1)
    stats.missing_ohl = int(no_ohl.sum())
    out = out.loc[~no_ohl]

    # 4. Impossible bars.
    invalid = _invalid_ohlc(out)
    stats.invalid_ohlc = int(invalid.sum())
    out = out.loc[~invalid].sort_values("date").reset_index(drop=True)

    if asset_type != "crypto":
        glitch = _scale_glitches(out["close"].to_numpy("float64"))
        stats.scale_glitch = int(glitch.sum())
        out = out.loc[~glitch].reset_index(drop=True)

    # 5. Flags on the rows that survive.
    flags = np.zeros(len(out), dtype=np.int64)

    zero_vol = (out["volume"] == 0).to_numpy()
    flags[zero_vol] |= QualityFlag.ZERO_VOLUME
    stats.zero_volume = int(zero_vol.sum())

    if asset_type != "crypto":  # crypto routinely moves this much; the rule targets equities
        logret = np.log(out["close"] / out["close"].shift(1)).to_numpy()
        extreme = np.abs(np.nan_to_num(logret)) > EXTREME_LOG_RETURN
        flags[extreme] |= QualityFlag.EXTREME_RETURN
        stats.extreme_returns = int(extreme.sum())

    missing_days = _missing_trading_days(out["date"], asset_type)
    after_gap = missing_days > max_gap_days
    flags[after_gap] |= QualityFlag.AFTER_GAP
    stats.gaps = int(after_gap.sum())
    dates = out["date"].dt.date.to_numpy()
    stats.gap_ranges = [(dates[i - 1], dates[i]) for i in np.flatnonzero(after_gap)]

    out["quality_flags"] = flags
    stats.rows_out = len(out)
    if len(out):
        stats.first_date, stats.last_date = dates[0], dates[-1]
    return CleanResult(out, stats)


def _invalid_ohlc(df: pd.DataFrame) -> pd.Series:
    o, h, lo, c, v = (df[k] for k in ("open", "high", "low", "close", "volume"))
    body_hi = np.maximum(o, c)
    body_lo = np.minimum(o, c)
    return (
        (df[["open", "high", "low", "close"]] <= 0).any(axis=1)
        | (h < body_hi * (1 - REL_TOL))
        | (lo > body_lo * (1 + REL_TOL))
        | (h < lo * (1 - REL_TOL))
        | v.isna()
        | (v < 0)
    )


def _scale_glitches(close: np.ndarray) -> np.ndarray:
    """True for the bars of a short run at a wrong scale (see GLITCH_FACTOR)."""
    bad = np.zeros(len(close), dtype=bool)
    if len(close) < 3:
        return bad
    jumps = np.abs(np.diff(np.log(close))) >= np.log(GLITCH_FACTOR)
    for i in (int(j) + 1 for j in np.flatnonzero(jumps)):  # first bar after each jump
        if bad[i - 1]:
            continue  # this is the jump back
        before = close[i - 1]
        for end in range(i + 1, min(i + GLITCH_BARS, len(close) - 1) + 1):
            if abs(close[end] / before - 1) <= GLITCH_RETURN:
                bad[i:end] = True
                break
    return bad


def _missing_trading_days(dates: pd.Series, asset_type: AssetType) -> np.ndarray:
    """Trading days with no bar between each row and the previous one (0 for the first row).

    Crypto trades every calendar day. Other assets are counted in weekdays: exchange holidays
    are not modelled, so a normal holiday counts as 1 missing day, well under the threshold.
    """
    if len(dates) < 2:
        return np.zeros(len(dates), dtype=np.int64)
    d = dates.to_numpy().astype("datetime64[D]")
    prev, cur = d[:-1], d[1:]
    if asset_type == "crypto":
        between = (cur - prev).astype(np.int64) - 1
    else:
        # weekdays strictly between prev and cur
        between = np.busday_count(prev + np.timedelta64(1, "D"), cur)
    return np.concatenate([[0], between]).astype(np.int64)
