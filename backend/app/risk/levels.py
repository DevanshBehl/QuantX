"""Stop-loss, take-profit, risk/reward and position size for one trade (plan §15).

These depend only on prices and the risk settings, **never on model probabilities**. The
portfolio-level parts of Module F (exposure, drawdown, limits) come with the backtester.

    stop   = entry − k_sl · ATR          (long; mirrored for a short)
    target = entry + k_tp · ATR
    R:R    = (target − entry) / (entry − stop) = k_tp / k_sl
    size   = risk_per_trade / ((entry − stop) / entry)   as a share of equity, ≤ max_position

Fixed-fractional sizing: if the stop is hit, the loss is `risk_per_trade` of equity (1% by
default), whatever the asset's volatility. Volatile assets therefore get smaller positions.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Levels:
    entry: float
    stop_loss: float
    take_profit: float
    risk_reward: float


def trade_levels(
    entry: float, atr: float, k_sl: float, k_tp: float, side: Literal["long", "short"] = "long"
) -> Levels:
    """ATR-based stop and target around `entry` (the last close; the fill is the next open)."""
    if not (entry > 0 and atr > 0 and k_sl > 0 and k_tp > 0):
        raise ValueError("entry, atr, k_sl and k_tp must be positive")
    sign = 1 if side == "long" else -1
    stop = entry - sign * k_sl * atr
    target = entry + sign * k_tp * atr
    return Levels(entry, stop, target, abs(target - entry) / abs(entry - stop))


def position_size_pct(
    levels: Levels, risk_per_trade: float, max_position_pct: float, scale: float = 1.0
) -> float:
    """Share of equity to commit (0–max_position_pct), before the next-open fill.

    `scale` shrinks the result, e.g. 0.5 under moderate manipulation risk (plan §15)."""
    stop_distance = abs(levels.entry - levels.stop_loss) / levels.entry
    if stop_distance <= 0 or not math.isfinite(stop_distance):
        return 0.0
    return min(risk_per_trade / stop_distance, max_position_pct) * scale
