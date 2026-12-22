"""Backtest metrics (plan §16.3): returns, risk-adjusted ratios, drawdown, trade statistics.

Daily returns come from the equity curve. Annualization uses the curve's own frequency
(observations per calendar year), so a crypto-only run (365 days) and a stock run (252) are
both scaled correctly; CAGR uses calendar time.

    Sharpe  = √N · mean(r − rf) / std(r)
    Sortino = √N · mean(r − rf) / √mean(min(r − rf, 0)²)        (Sortino & Price, 1994)
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from app.risk.measures import max_drawdown


def periods_per_year(dates: pd.Series) -> float:
    d = pd.to_datetime(dates)
    days = (d.iloc[-1] - d.iloc[0]).days
    return (len(d) - 1) / (days / 365.25) if days > 0 else float("nan")


def sharpe(r: np.ndarray, ppy: float, rf_daily: float = 0.0) -> float:
    x = np.asarray(r, dtype="float64") - rf_daily
    sd = x.std(ddof=1) if len(x) > 1 else float("nan")
    return float(math.sqrt(ppy) * x.mean() / sd) if sd and sd > 0 else float("nan")


def sortino(r: np.ndarray, ppy: float, rf_daily: float = 0.0) -> float:
    x = np.asarray(r, dtype="float64") - rf_daily
    dd = math.sqrt(np.mean(np.minimum(x, 0.0) ** 2)) if len(x) else 0.0
    return float(math.sqrt(ppy) * x.mean() / dd) if dd > 0 else float("nan")


def equity_metrics(equity: pd.DataFrame, rf_annual: float = 0.0) -> dict[str, float]:
    """Metrics of an equity curve (columns date, equity)."""
    if len(equity) < 2:
        return {
            k: float("nan")
            for k in ("total_return", "cagr", "sharpe", "sortino", "volatility", "max_drawdown")
        }
    e = equity["equity"].to_numpy(dtype="float64")
    r = e[1:] / e[:-1] - 1
    ppy = periods_per_year(equity["date"])
    days = (pd.Timestamp(equity["date"].iloc[-1]) - pd.Timestamp(equity["date"].iloc[0])).days
    rf_d = (1 + rf_annual) ** (1 / ppy) - 1 if rf_annual else 0.0
    total = e[-1] / e[0] - 1
    return {
        "total_return": float(total),
        "cagr": float((e[-1] / e[0]) ** (365.25 / days) - 1) if days > 0 else float("nan"),
        "sharpe": sharpe(r, ppy, rf_d),
        "sortino": sortino(r, ppy, rf_d),
        "volatility": float(r.std(ddof=1) * math.sqrt(ppy)) if len(r) > 1 else float("nan"),
        "max_drawdown": max_drawdown(e),
    }


def trade_metrics(trades: pd.DataFrame) -> dict[str, float]:
    n = len(trades)
    if n == 0:
        return {
            "n_trades": 0,
            "win_rate": float("nan"),
            "profit_factor": float("nan"),
            "avg_trade_return": float("nan"),
            "avg_bars_held": float("nan"),
        }
    pnl = trades["pnl"].to_numpy(dtype="float64")
    gains, losses = pnl[pnl > 0].sum(), pnl[pnl < 0].sum()
    return {
        "n_trades": int(n),
        "win_rate": float((pnl > 0).mean()),
        "profit_factor": float(gains / abs(losses)) if losses < 0 else float("inf"),
        "avg_trade_return": float(trades["return_pct"].mean()),
        "avg_bars_held": float(trades["bars_held"].mean()),
    }


def summarize(result: Any, rf_annual: float = 0.0) -> dict[str, float]:
    """All §16.3 metrics for an engine Result."""
    eq = result.equity
    out = equity_metrics(eq, rf_annual) | trade_metrics(result.trades)
    out["exposure"] = float((eq["n_positions"] > 0).mean()) if len(eq) else float("nan")
    out["avg_gross_exposure"] = float(eq["exposure"].mean()) if len(eq) else float("nan")
    out["total_costs"] = float(result.costs.get("commission", 0) + result.costs.get("slippage", 0))
    out["commission"] = float(result.costs.get("commission", 0))
    out["slippage"] = float(result.costs.get("slippage", 0))
    out["turnover"] = float(
        result.costs.get("traded_notional", 0) / result.settings.initial_capital
    )
    return out
