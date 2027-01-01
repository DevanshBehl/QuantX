"""Portfolio overview and limit checks (plan §15, endpoint #17).

`equity` is the account's total value (cash + positions). Positions are valued at each asset's
latest close. Checks: max position per asset, max gross exposure (no leverage), max number of
positions, and non-negative cash.

Portfolio volatility uses the trailing 60 daily returns of the holdings, on the dates all of
them traded, with weights = current value / equity: σ_p = √(wᵀ Σ w) · √252. The drawdown is
that of today's holdings replayed over the last year (hypothetical: positions held unchanged,
cash flat), because the account's own history is not known to the API.

Holdings in another currency: prices, the ATR and the stop stay in the asset's own currency; values,
profit and risk are converted at the latest rate. Volatility and drawdown use each day's rate, so
they include exchange-rate moves. The profit does not: the rate on the purchase day is not known.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from app.core.config import RiskConfig
from app.features.indicators import atr
from app.risk.measures import TRADING_DAYS, drawdown

VOL_WINDOW = 60
DD_WINDOW = 252


@dataclass
class Holding:
    symbol: str
    quantity: float
    entry_price: float
    bars: pd.DataFrame  # date, high, low, close, sorted, in the asset's own currency
    currency: str | None = None
    rate: float = 1.0  # one unit of that currency in the portfolio's, at the latest stored rate
    fx: pd.Series | None = None  # the same on each bar's date


@dataclass
class Overview:
    exposure_by_asset: list[dict[str, Any]]
    gross_exposure: float
    market_value: float
    cash: float
    cash_pct: float
    open_risk: float
    portfolio_vol: float | None
    current_drawdown: float | None
    max_drawdown_1y: float | None
    limit_breaches: list[dict[str, Any]] = field(default_factory=list)


def overview(equity: float, holdings: list[Holding], risk: RiskConfig) -> Overview:
    rows, values, risks = [], [], []
    for h in holdings:
        last = float(h.bars["close"].iloc[-1])
        value = h.quantity * last * h.rate
        a = atr(h.bars["high"], h.bars["low"], h.bars["close"], 14).iloc[-1]
        stop = h.entry_price - risk.k_sl * float(a) if math.isfinite(a) else None
        dist = max(last - stop, 0.0) * h.quantity * h.rate if stop is not None else 0.0
        rows.append(
            {
                "symbol": h.symbol,
                "currency": h.currency,
                "fx_rate": h.rate,
                "quantity": h.quantity,
                "last_price": last,
                "value": value,
                "weight": value / equity,
                "entry_price": h.entry_price,
                "unrealized_pnl": (last - h.entry_price) * h.quantity * h.rate,
                "stop_loss": stop,
                "risk_to_stop": dist,
            }
        )
        values.append(value)
        risks.append(dist)
    market_value = float(sum(values))
    cash = equity - market_value
    out = Overview(
        exposure_by_asset=sorted(rows, key=lambda r: -r["value"]),
        gross_exposure=market_value / equity,
        market_value=market_value,
        cash=cash,
        cash_pct=cash / equity,
        open_risk=float(sum(risks)),
        portfolio_vol=None,
        current_drawdown=None,
        max_drawdown_1y=None,
    )
    if holdings:
        closes = pd.concat(
            [_converted(h) for h in holdings],
            axis=1,
            join="inner",
        ).sort_index()
        closes = closes.dropna()  # days before the first stored rate
        qty = np.array([h.quantity for h in holdings])
        rets = np.log(closes).diff().dropna().tail(VOL_WINDOW)
        if len(rets) >= 20:
            w = np.array(values) / equity
            cov = np.cov(rets.to_numpy().T, ddof=1).reshape(len(holdings), len(holdings))
            var = float(w @ cov @ w)
            out.portfolio_vol = math.sqrt(max(var, 0.0) * TRADING_DAYS)
        path = (closes.tail(DD_WINDOW).to_numpy() * qty).sum(axis=1) + cash
        if len(path) and (path > 0).all():
            dd = drawdown(path)
            out.current_drawdown, out.max_drawdown_1y = float(dd[-1]), float(dd.min())
    out.limit_breaches = breaches(out, risk)
    return out


def _converted(h: Holding) -> pd.Series:
    """Daily closes in the portfolio's currency."""
    close = h.bars.set_index("date")["close"].rename(h.symbol)
    return close if h.fx is None else close * h.fx.to_numpy()


def breaches(o: Overview, risk: RiskConfig) -> list[dict[str, Any]]:
    found = []
    for r in o.exposure_by_asset:
        if r["weight"] > risk.max_position_pct + 1e-9:
            found.append(
                {
                    "limit": "MAX_POSITION",
                    "symbol": r["symbol"],
                    "value": r["weight"],
                    "max": risk.max_position_pct,
                }
            )
    if o.gross_exposure > risk.max_gross_exposure + 1e-9:
        found.append(
            {
                "limit": "MAX_GROSS_EXPOSURE",
                "value": o.gross_exposure,
                "max": risk.max_gross_exposure,
            }
        )
    if len(o.exposure_by_asset) > risk.max_positions:
        found.append(
            {"limit": "MAX_POSITIONS", "value": len(o.exposure_by_asset), "max": risk.max_positions}
        )
    if o.cash < -1e-9:
        found.append({"limit": "NEGATIVE_CASH", "value": o.cash, "max": 0.0})
    return found
