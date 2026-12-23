"""Volatility, drawdown and share sizing (plan §15). Prices only, never model probabilities."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

TRADING_DAYS = 252
CRYPTO_DAYS = 365


def periods_per_year(asset_type: str) -> int:
    """Crypto trades every calendar day; everything else on ~252 sessions."""
    return CRYPTO_DAYS if asset_type == "crypto" else TRADING_DAYS


def historical_vol(close: pd.Series, n: int, asset_type: str = "equity") -> float:
    """σ_n = std of the last n daily log returns × √(periods per year). NaN if too short."""
    r = np.log(close.astype("float64")).diff().dropna().tail(n)
    if len(r) < n or n < 2:
        return float("nan")
    return float(r.std(ddof=1) * math.sqrt(periods_per_year(asset_type)))


def rolling_vol(close: pd.Series, n: int, asset_type: str = "equity") -> pd.Series:
    """historical_vol at every bar: σ_n over the n log returns ending there (NaN in the warm-up).
    The value on the last bar equals historical_vol(close, n, asset_type)."""
    r = np.log(close.astype("float64")).diff()
    return r.rolling(n, min_periods=n).std(ddof=1) * math.sqrt(periods_per_year(asset_type))


def drawdown(equity: pd.Series | np.ndarray) -> np.ndarray:
    """DD_t = equity_t / max_{s≤t} equity_s − 1 (0 at a new high, negative below it)."""
    e = np.asarray(equity, dtype="float64")
    if e.size == 0:
        return e
    dd: np.ndarray = e / np.maximum.accumulate(e) - 1
    return dd


def max_drawdown(equity: pd.Series | np.ndarray) -> float:
    dd = drawdown(equity)
    return float(dd.min()) if dd.size else 0.0


def shares_for(
    equity: float,
    entry: float,
    stop: float,
    risk_per_trade: float,
    max_position_pct: float,
    fractional: bool,
    scale: float = 1.0,
) -> float:
    """Fixed-fractional size: lose `risk_per_trade` of equity if the stop is hit, never more
    than `max_position_pct` of equity in one asset. Whole shares unless `fractional`."""
    distance = abs(entry - stop)
    if not (equity > 0 and entry > 0 and distance > 0):
        return 0.0
    qty = min(equity * risk_per_trade / distance, equity * max_position_pct / entry) * scale
    if fractional:
        return math.floor(qty * 1e8) / 1e8  # 8 decimals, like most crypto venues
    return float(math.floor(qty))
