"""What the model predicts: the direction of the next h bars (plan §10.3).

For each day t:

    r(t, h) = ln(C[t+h] / C[t])                       forward log return over h bars
    τ(t)    = k · σ20(t) · √h        (vol_scaled)    threshold from volatility known at t
            = fixed_threshold        (fixed)
    label   = UP if r > τ, DOWN if r < −τ, otherwise SIDEWAYS

σ20(t) is the standard deviation of the last 20 daily log returns, ending at t. Scaling by √h
turns a daily volatility into an h-day one (for independent returns, variance adds up).

This is the **only** module allowed to look forward in time (`shift(-h)`): a label is by
definition about the future. Each label also records `label_end`, the date of bar t+h, which
the splitter uses to stop a label from reaching into the next data split.

The horizon counts **bars** (trading sessions): 5 bars is about a calendar week for stocks and
5 calendar days for crypto, which trades every day.
"""

from __future__ import annotations

from typing import Final, Literal

import numpy as np
import pandas as pd

from app.core.constants import CLASSES
from app.features.market_features import segment_ids

DOWN: Final = CLASSES.index("DOWN")  # 0
SIDEWAYS: Final = CLASSES.index("SIDEWAYS")  # 1
UP: Final = CLASSES.index("UP")  # 2
LABEL_COLUMNS: Final = ("fwd_ret", "tau", "label", "label_end")
VOL_WINDOW: Final = 20


def make_labels(
    bars: pd.DataFrame,
    horizon: int = 5,
    mode: Literal["fixed", "vol_scaled"] = "vol_scaled",
    k: float = 0.5,
    fixed_threshold: float = 0.01,
) -> pd.DataFrame:
    """Labels for one asset's bars (sorted; columns date, close, optional quality_flags).

    Returns LABEL_COLUMNS on the same index. `label` is a float (0, 1, 2 or NaN): NaN where the
    future is not known yet (the last h bars), where the window would cross a data gap, or
    during the volatility warm-up.
    """
    if horizon < 1:
        raise ValueError("horizon must be ≥ 1")
    parts = [
        _segment_labels(seg, horizon, mode, k, fixed_threshold)
        for _, seg in bars.groupby(segment_ids(bars), sort=True)
    ]
    if not parts:
        return pd.DataFrame(columns=list(LABEL_COLUMNS), index=bars.index)
    return pd.concat(parts).loc[bars.index, list(LABEL_COLUMNS)]


def _segment_labels(
    b: pd.DataFrame, h: int, mode: str, k: float, fixed_threshold: float
) -> pd.DataFrame:
    c = b["close"].astype("float64")
    fwd = np.log(c.shift(-h) / c)  # the deliberate look-ahead
    if mode == "vol_scaled":
        sigma = np.log(c / c.shift(1)).rolling(VOL_WINDOW, min_periods=VOL_WINDOW).std()
        tau = k * sigma * np.sqrt(h)
    elif mode == "fixed":
        tau = pd.Series(fixed_threshold, index=b.index, dtype="float64")
    else:
        raise ValueError(f"unknown threshold mode {mode!r}")

    label = pd.Series(float(SIDEWAYS), index=b.index)
    label[fwd > tau] = UP
    label[fwd < -tau] = DOWN
    label[fwd.isna() | tau.isna()] = np.nan
    return pd.DataFrame(
        {"fwd_ret": fwd, "tau": tau, "label": label, "label_end": b["date"].shift(-h)}
    )
