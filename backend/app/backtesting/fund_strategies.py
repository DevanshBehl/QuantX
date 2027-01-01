"""Simple, model-free strategies on one index fund listed outside the US.

Each rule is either fully invested in the fund or fully in cash. The rules are textbook settings,
fixed before any result was seen; nothing here is fitted or tuned.

Differences from `engine.py`, and why:

* **No stops, 5-day exits or 20% cap.** Those belong to the prediction system and would make
  "buy and keep" impossible to simulate.
* **Trades fill at the next session's close**, not its open. Yahoo's opening prices for the Indian
  funds are often wrong (NIFTYBEES.NS opens 10-15% away from both closes on many days in 2020), and
  would create false profits and losses. The closes follow the index.
* **Starts in 2014 at the earliest.** For much of 2012-13 Yahoo has no volume for the Indian funds.

A decision uses closes up to day t and fills at the close of t + 1, paying slippage and commission.
On a day without volume nothing can be traded. Positions still open at the end are valued, not sold.
Prices include dividends, except for PRICE_ONLY. Taxes are not simulated.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Any, Final

import numpy as np
import pandas as pd

from app.backtesting.metrics import equity_metrics
from app.core.exceptions import InsufficientData

EARLIEST: Final = date(2014, 1, 1)
WARMUP: Final = 200  # closes needed before the first decision, for every rule
MIN_SESSIONS: Final = 250
# Yahoo adjusts ISF.L for a hundredth of each dividend (pence against pounds), so its prices leave
# out nearly all of them: about 3-4% a year.
PRICE_ONLY: Final = frozenset({"ISF.L"})
RULES: Final = {
    "hold": "Buy and hold",
    "sma200": "Above 200-day average",
    "cross": "50-day above 200-day average",
}


@dataclass(frozen=True)
class Costs:
    commission: float  # fraction of the traded amount, each way
    slippage: float
    cash_rate: float = 0.0  # yearly interest on uninvested cash


@dataclass
class Run:
    equity: pd.DataFrame  # date, equity; the first row is the starting capital
    trades: int  # buys + sells
    costs: float
    invested: float  # share of sessions that end with a holding


def wanted(close: np.ndarray, rule: str) -> np.ndarray:
    """For each day: does the rule want to hold the fund, knowing closes up to that day?"""
    if rule == "hold":
        return np.ones(len(close), dtype=bool)
    c = pd.Series(close)
    slow = c.rolling(200).mean()
    fast = c if rule == "sma200" else c.rolling(50).mean()
    return np.asarray((fast > slow).to_numpy(), dtype=bool)


def simulate(bars: pd.DataFrame, want: np.ndarray, first: int, capital: float, costs: Costs) -> Run:
    """Trade `want` from row `first` (≥ 1) to the last row."""
    days = pd.DatetimeIndex(bars["date"])
    close = bars["close"].to_numpy("float64")
    volume = bars["volume"].to_numpy("float64")
    cash, shares, paid, trades, held = capital, 0.0, 0.0, 0, 0
    rows = [(days[first - 1], capital)]
    for i in range(first, len(close)):
        if costs.cash_rate:
            cash *= (1 + costs.cash_rate) ** ((days[i] - days[i - 1]).days / 365.25)
        if want[i - 1] != (shares > 0) and volume[i] > 0:
            if shares:
                price = close[i] * (1 - costs.slippage)
                fee = shares * price * costs.commission
                paid += fee + shares * (close[i] - price)
                cash += shares * price - fee
                shares, trades = 0.0, trades + 1
            else:
                price = close[i] * (1 + costs.slippage)
                n = float(math.floor(cash / (price * (1 + costs.commission))))
                if n > 0:
                    fee = n * price * costs.commission
                    paid += fee + n * (price - close[i])
                    cash -= n * price + fee
                    shares, trades = n, trades + 1
        held += shares > 0
        rows.append((days[i], cash + shares * close[i]))
    return Run(pd.DataFrame(rows, columns=["date", "equity"]), trades, paid, held / (len(rows) - 1))


def growth_gap(
    a: pd.DataFrame, b: pd.DataFrame, block: int = 20, n: int = 2000, seed: int = 0
) -> tuple[float, float, float]:
    """Yearly log growth of `a` minus `b`, with a 95% interval. The same blocks of consecutive days
    are resampled from both, so what they have in common cancels out."""
    d = np.diff(np.log(a["equity"].to_numpy())) - np.diff(np.log(b["equity"].to_numpy()))
    years = (a["date"].iloc[-1] - a["date"].iloc[0]).days / 365.25
    per_year = len(d) / years
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, len(d) - block + 1, size=(n, math.ceil(len(d) / block)))
    idx = (starts[:, :, None] + np.arange(block)).reshape(n, -1)[:, : len(d)]
    lo, hi = np.quantile(d[idx].mean(axis=1), [0.025, 0.975])
    return float(d.mean() * per_year), float(lo * per_year), float(hi * per_year)


def compare(
    bars: pd.DataFrame, capital: float, costs: Costs, start: date = EARLIEST
) -> dict[str, dict[str, Any]]:
    """Every rule on the same fund, days and capital: {rule: {run, metrics, gap}}."""
    bars = bars.sort_values("date").reset_index(drop=True)
    days = pd.to_datetime(bars["date"])
    first = max(int((days < pd.Timestamp(max(start, EARLIEST))).sum()), WARMUP)
    if len(bars) - first < MIN_SESSIONS:
        raise InsufficientData(
            f"At least {MIN_SESSIONS} sessions are needed after the first {WARMUP}.",
            {"sessions": max(len(bars) - first, 0)},
        )
    close = bars["close"].to_numpy("float64")
    runs = {r: simulate(bars, wanted(close, r), first, capital, costs) for r in RULES}
    return {
        r: {
            "run": run,
            "metrics": equity_metrics(run.equity),
            "gap": None if r == "hold" else growth_gap(run.equity, runs["hold"].equity),
        }
        for r, run in runs.items()
    }
