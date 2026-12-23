"""Event-driven daily backtester (plan §16.1–16.2). Long-only in this version.

For each date t, for each asset with a bar on t (in symbol order):

1. **Execute orders queued after close t−1** at the open of t: exits fill at open·(1 − s),
   entries at open·(1 + s). Commission c is charged on the notional of each side. An entry is
   shrunk to what cash can pay for.
2. **Stops and targets** on t's high and low. If low ≤ stop the exit fills at
   min(open, stop)·(1 − s): a gap through the stop fills at the worse open. Otherwise, if
   high ≥ target, it fills at max(open, target)·(1 − s). If both are touched in one bar the
   stop is assumed to come first (conservative).
3. **Time exit**: after `holding_bars` bars (the prediction horizon) an exit is queued for the
   next open.

Then:

4. **Mark to market** at each asset's latest close: equity = cash + Σ quantity × close.
5. **Signals for t** (computed from data ≤ close t) queue orders for the next open: BUY opens a
   position if none is held, SELL queues an exit, HOLD and NO_TRADE do nothing (stops stay).

A signal on t therefore never fills on t. Entry size: fixed-fractional risk on the stop
distance (k_sl·ATR at the signal), at most `max_position_pct` of equity, halved under moderate
manipulation risk (`size_scale` 0.5), capped at `adv_participation` of the 20-day average dollar
volume (the excess is not filled; the cut is logged), at most `max_positions` open, and gross
exposure ≤ `max_gross_exposure` (no leverage). Whole shares, fractional for crypto. Positions
still open at the end are closed at the last close (with slippage and commission). Idle cash
earns `risk_free` (annual, default 0).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from app.core.config import AppConfig
from app.features.indicators import atr as atr_indicator
from app.risk.measures import shares_for

EXIT_REASONS = ("sl", "tp", "time", "signal", "end")  # sl = stop-loss, tp = take-profit


@dataclass(frozen=True)
class Settings:
    initial_capital: float = 100_000.0
    commission_bps: float = 10.0
    slippage_bps: float = 5.0
    crypto_slippage_bps: float = 10.0
    risk_per_trade: float = 0.01
    max_position_pct: float = 0.20
    max_gross_exposure: float = 1.0
    max_positions: int = 5
    k_sl: float = 2.0
    k_tp: float = 3.0
    holding_bars: int = 5
    adv_participation: float = 0.01
    adv_window: int = 20
    risk_free: float = 0.0

    @classmethod
    def from_config(cls, cfg: AppConfig, **overrides: Any) -> Settings:
        base = cls(
            initial_capital=cfg.backtest.initial_capital,
            commission_bps=cfg.costs.commission_bps,
            slippage_bps=cfg.costs.slippage_bps,
            crypto_slippage_bps=cfg.costs.crypto_slippage_bps,
            risk_per_trade=cfg.risk.risk_per_trade,
            max_position_pct=cfg.risk.max_position_pct,
            max_gross_exposure=cfg.risk.max_gross_exposure,
            max_positions=cfg.risk.max_positions,
            k_sl=cfg.risk.k_sl,
            k_tp=cfg.risk.k_tp,
            holding_bars=cfg.labels.horizon,
            adv_participation=cfg.backtest.adv_participation,
        )
        return cls(**{**base.__dict__, **overrides})

    def slippage(self, asset_type: str) -> float:
        bps = self.crypto_slippage_bps if asset_type == "crypto" else self.slippage_bps
        return bps / 10_000

    @property
    def commission(self) -> float:
        return self.commission_bps / 10_000


@dataclass
class _Position:
    symbol: str
    qty: float
    entry_date: pd.Timestamp
    entry_price: float
    stop: float
    target: float
    entry_costs: float
    bars_held: int = 0
    exit_reason: str | None = None  # set when an exit is queued for the next open


@dataclass
class _Entry:
    symbol: str
    qty: float
    atr: float
    signal_date: pd.Timestamp


@dataclass
class Result:
    equity: pd.DataFrame  # date, equity, cash, positions_value, exposure, n_positions
    trades: pd.DataFrame
    orders: pd.DataFrame  # every order decision that was cut or skipped, with its reason
    settings: Settings
    costs: dict[str, float] = field(default_factory=dict)


class _Asset:
    """Per-asset arrays and a date → row lookup."""

    def __init__(self, symbol: str, bars: pd.DataFrame, asset_type: str, s: Settings) -> None:
        b = bars.sort_values("date").reset_index(drop=True)
        self.symbol, self.asset_type = symbol, asset_type
        self.dates = pd.to_datetime(b["date"]).to_numpy()
        self.open = b["open"].to_numpy("float64")
        self.high = b["high"].to_numpy("float64")
        self.low = b["low"].to_numpy("float64")
        self.close = b["close"].to_numpy("float64")
        self.atr = atr_indicator(b["high"], b["low"], b["close"], 14).to_numpy("float64")
        dollar = b["close"] * b["volume"]
        self.adv = dollar.rolling(s.adv_window, min_periods=s.adv_window).mean().to_numpy()
        self.row = {pd.Timestamp(d): i for i, d in enumerate(self.dates)}
        self.slip = s.slippage(asset_type)
        self.fractional = asset_type == "crypto"


def run(
    bars: dict[str, pd.DataFrame],
    signals: pd.DataFrame,
    settings: Settings,
    asset_types: dict[str, str] | None = None,
    start: Any = None,
    end: Any = None,
) -> Result:
    """Simulate `signals` (columns symbol, date, decision; optional size_scale) on `bars`.

    Only dates in [start, end] are simulated (default: the signals' first to the bars' last
    date). Bars before `start` are still used for ATR and average volume."""
    s = settings
    types = asset_types or {}
    assets = {sym: _Asset(sym, b, types.get(sym, "equity"), s) for sym, b in sorted(bars.items())}
    sig = signals.copy()
    sig["date"] = pd.to_datetime(sig["date"])
    if "size_scale" not in sig:
        sig["size_scale"] = 1.0
    by_day: dict[pd.Timestamp, list[tuple[str, str, float]]] = {}
    for sym, day, dec, scale in sig[["symbol", "date", "decision", "size_scale"]].itertuples(
        index=False
    ):
        by_day.setdefault(pd.Timestamp(day), []).append((sym, dec, float(scale)))

    all_dates = sorted({pd.Timestamp(d) for a in assets.values() for d in a.dates})
    lo = pd.Timestamp(start) if start is not None else (sig["date"].min() if len(sig) else None)
    hi = pd.Timestamp(end) if end is not None else None
    dates = [d for d in all_dates if (lo is None or d >= lo) and (hi is None or d <= hi)]

    cash = s.initial_capital
    held: dict[str, _Position] = {}
    pending: dict[str, _Entry] = {}
    last_close: dict[str, float] = {}
    trades: list[dict[str, Any]] = []
    orders: list[dict[str, Any]] = []
    equity_rows: list[dict[str, Any]] = []
    paid = {"commission": 0.0, "slippage": 0.0, "traded_notional": 0.0}
    daily_rf = (1 + s.risk_free) ** (1 / 365.25) - 1
    prev_day: pd.Timestamp | None = None

    def close_position(p: _Position, day: pd.Timestamp, raw: float, a: _Asset, why: str) -> None:
        nonlocal cash
        price = raw * (1 - a.slip)
        notional = p.qty * price
        fee = notional * s.commission
        cash += notional - fee
        paid["commission"] += fee
        paid["slippage"] += p.qty * raw * a.slip
        paid["traded_notional"] += notional
        costs = p.entry_costs + fee
        pnl = p.qty * (price - p.entry_price) - costs
        trades.append(
            {
                "symbol": p.symbol,
                "side": "long",
                "entry_date": p.entry_date,
                "entry_price": p.entry_price,
                "exit_date": day,
                "exit_price": price,
                "quantity": p.qty,
                "costs": costs,
                "pnl": pnl,
                "return_pct": pnl / (p.qty * p.entry_price),
                "exit_reason": why,
                "bars_held": p.bars_held,
            }
        )
        del held[p.symbol]

    for day in dates:
        if prev_day is not None and daily_rf:
            cash *= (1 + daily_rf) ** (day - prev_day).days
        prev_day = day
        for sym, a in assets.items():
            i = a.row.get(day)
            if i is None:
                continue
            o, h, low, c = a.open[i], a.high[i], a.low[i], a.close[i]
            # 1. orders queued after the previous close
            p = held.get(sym)
            if p is not None and p.exit_reason is not None:
                close_position(p, day, o, a, p.exit_reason)
            e = pending.pop(sym, None)
            if e is not None and sym not in held:
                price = o * (1 + a.slip)
                affordable = cash / (price * (1 + s.commission))
                qty = min(e.qty, _round(affordable, a.fractional))
                if qty < e.qty:
                    orders.append(
                        {
                            "date": day,
                            "symbol": sym,
                            "action": "BUY",
                            "reason": "cash",
                            "requested": e.qty,
                            "filled": qty,
                        }
                    )
                if qty > 0:
                    notional = qty * price
                    fee = notional * s.commission
                    cash -= notional + fee
                    paid["commission"] += fee
                    paid["slippage"] += qty * o * a.slip
                    paid["traded_notional"] += notional
                    held[sym] = _Position(
                        sym, qty, day, price, price - s.k_sl * e.atr, price + s.k_tp * e.atr, fee
                    )
            # 2. stops and targets on this bar (stop first)
            p = held.get(sym)
            if p is not None:
                if low <= p.stop:
                    close_position(p, day, min(o, p.stop), a, "sl")
                elif h >= p.target:
                    close_position(p, day, max(o, p.target), a, "tp")
            # 3. time exit
            p = held.get(sym)
            if p is not None:
                p.bars_held += 1
                if p.bars_held >= s.holding_bars and p.exit_reason is None:
                    p.exit_reason = "time"
            last_close[sym] = c

        # 4. mark to market
        positions_value = sum(p.qty * last_close[p.symbol] for p in held.values())
        equity = cash + positions_value

        # 5. signals → orders for the next open
        for sym, decision, scale in sorted(by_day.get(day, [])):
            if sym not in assets:
                continue
            a = assets[sym]
            i = a.row.get(day)
            if i is None:
                continue
            if decision == "SELL":
                p = held.get(sym)
                if p is not None and p.exit_reason is None:
                    p.exit_reason = "signal"
                pending.pop(sym, None)
                continue
            if decision != "BUY" or sym in held or sym in pending:
                continue
            skip = _entry_check(a, i, len(held) + len(pending), s)
            if skip:
                orders.append(
                    {
                        "date": day,
                        "symbol": sym,
                        "action": "BUY",
                        "reason": skip,
                        "requested": np.nan,
                        "filled": 0.0,
                    }
                )
                continue
            close, atr_now = a.close[i], a.atr[i]
            qty = shares_for(
                equity,
                close,
                close - s.k_sl * atr_now,
                s.risk_per_trade,
                s.max_position_pct,
                a.fractional,
                scale,
            )
            requested = qty
            cap = s.adv_participation * a.adv[i] / close
            committed = positions_value + sum(
                q.qty * last_close.get(q.symbol, 0.0) for q in pending.values()
            )
            room = max(s.max_gross_exposure * equity - committed, 0.0) / close
            for limit, reason in ((cap, "liquidity"), (room, "exposure")):
                if qty > limit:
                    qty = _round(limit, a.fractional)
                    orders.append(
                        {
                            "date": day,
                            "symbol": sym,
                            "action": "BUY",
                            "reason": reason,
                            "requested": requested,
                            "filled": qty,
                        }
                    )
            if qty <= 0:
                if requested <= 0:
                    orders.append(
                        {
                            "date": day,
                            "symbol": sym,
                            "action": "BUY",
                            "reason": "size_zero",
                            "requested": requested,
                            "filled": 0.0,
                        }
                    )
                continue
            pending[sym] = _Entry(sym, qty, float(atr_now), day)

        equity_rows.append(
            {
                "date": day,
                "equity": equity,
                "cash": cash,
                "positions_value": positions_value,
                "exposure": positions_value / equity if equity > 0 else 0.0,
                "n_positions": len(held),
            }
        )

    # positions still open: close at the last close
    if dates:
        for sym in sorted(held):
            a = assets[sym]
            close_position(held[sym], dates[-1], last_close[sym], a, "end")
        last = equity_rows[-1]
        last.update(equity=cash, cash=cash, positions_value=0.0, exposure=0.0, n_positions=0)

    trade_cols = [
        "symbol",
        "side",
        "entry_date",
        "entry_price",
        "exit_date",
        "exit_price",
        "quantity",
        "costs",
        "pnl",
        "return_pct",
        "exit_reason",
        "bars_held",
    ]
    return Result(
        equity=pd.DataFrame(
            equity_rows,
            columns=["date", "equity", "cash", "positions_value", "exposure", "n_positions"],
        ),
        trades=pd.DataFrame(trades, columns=trade_cols),
        orders=pd.DataFrame(
            orders, columns=["date", "symbol", "action", "reason", "requested", "filled"]
        ),
        settings=s,
        costs=paid,
    )


def _entry_check(a: _Asset, i: int, open_count: int, s: Settings) -> str | None:
    if open_count >= s.max_positions:
        return "max_positions"
    if not (math.isfinite(a.atr[i]) and a.atr[i] > 0):
        return "no_atr"
    if not math.isfinite(a.adv[i]):
        return "no_volume_history"
    return None


def _round(qty: float, fractional: bool) -> float:
    if qty <= 0 or not math.isfinite(qty):
        return 0.0
    return math.floor(qty * 1e8) / 1e8 if fractional else float(math.floor(qty))


def buy_and_hold(
    bars: dict[str, pd.DataFrame],
    settings: Settings,
    start: Any,
    end: Any = None,
    asset_types: dict[str, str] | None = None,
) -> pd.DataFrame:
    """Equal-weight buy-and-hold benchmark: capital split equally, each asset bought at its first
    open on or after `start` (slippage and commission on entry), held to the end. An asset that
    starts trading later (a later listing) keeps its share as cash until its first open (D59).

    Returns date, equity over the union of the assets' dates in [start, end]."""
    s = settings
    types = asset_types or {}
    lo, hi = pd.Timestamp(start), pd.Timestamp(end) if end is not None else None
    budget = s.initial_capital / max(len(bars), 1)
    parts = []
    for sym, b in sorted(bars.items()):
        b = b.assign(date=pd.to_datetime(b["date"])).sort_values("date")
        b = b.loc[(b["date"] >= lo) & ((b["date"] <= hi) if hi is not None else True)]
        if b.empty:
            continue
        a_type = types.get(sym, "equity")
        price = float(b["open"].iloc[0]) * (1 + s.slippage(a_type))
        q = _round(budget / (price * (1 + s.commission)), a_type == "crypto")
        left = budget - q * price * (1 + s.commission)  # rounding remainder stays as cash
        parts.append((b["date"].iloc[0], (b.set_index("date")["close"] * q + left).rename(sym)))
    if not parts:
        return pd.DataFrame(columns=["date", "equity"])
    holdings = pd.concat([p for _, p in parts], axis=1, sort=True).ffill()
    # before an asset's first bar its budget is cash; budgets of assets with no bars stay cash
    for k, (first, _) in enumerate(parts):
        holdings.loc[holdings.index < first, holdings.columns[k]] = budget
    idle = s.initial_capital - budget * len(parts)
    equity = holdings.sum(axis=1) + idle
    return pd.DataFrame({"date": holdings.index, "equity": equity.to_numpy("float64")})
