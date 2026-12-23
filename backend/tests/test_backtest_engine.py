"""Backtest engine core and metrics (plan §16, §21.2 'Backtesting').

Bars are hand-built: 30 flat warm-up bars (high − low = 2, so ATR(14) = 2 exactly; huge volume
so liquidity never binds), then a scenario. With entry 100: stop 96, target 106."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from app.backtesting.engine import Settings, buy_and_hold, run
from app.backtesting.metrics import equity_metrics, sharpe, sortino, summarize, trade_metrics
from app.risk.measures import drawdown, historical_vol, max_drawdown, shares_for

WARM = 30
FREE = Settings(commission_bps=0, slippage_bps=0, crypto_slippage_bps=0)


def make(
    scenario: list[tuple[float, float, float, float]],
    volume: float = 1e12,
    start: str = "2024-01-01",
) -> pd.DataFrame:
    rows = [(100.0, 101.0, 99.0, 100.0)] * WARM + scenario
    o, h, lo, c = map(np.array, zip(*rows, strict=True))
    return pd.DataFrame(
        {
            "date": pd.bdate_range(start, periods=len(rows)),
            "open": o,
            "high": h,
            "low": lo,
            "close": c,
            "volume": volume,
        }
    )


def flat(n: int) -> list[tuple[float, float, float, float]]:
    return [(100.0, 101.0, 99.0, 100.0)] * n


def buy_on(
    bars: pd.DataFrame, i: int, symbol: str = "A", decision: str = "BUY", **extra: float
) -> pd.DataFrame:
    return pd.DataFrame(
        [{"symbol": symbol, "date": bars["date"].iloc[i], "decision": decision, **extra}]
    )


def test_signal_fills_at_next_open_never_same_day() -> None:
    bars = make([(100, 101, 99, 100), (102, 103, 101, 102)] + flat(10))
    res = run({"A": bars}, buy_on(bars, WARM), FREE)
    t = res.trades.iloc[0]
    assert t["entry_date"] == bars["date"].iloc[WARM + 1]  # the day after the signal
    assert t["entry_price"] == 102.0  # that day's open
    eq = res.equity.set_index("date")
    assert eq.loc[bars["date"].iloc[WARM], "n_positions"] == 0


def test_sizing_and_levels() -> None:
    bars = make(flat(12))
    res = run({"A": bars}, buy_on(bars, WARM), FREE)
    t = res.trades.iloc[0]
    # risk 1% of 100k over a stop 2·ATR = 4 away → 250 shares; 20% cap → 200 shares
    assert t["quantity"] == 200
    assert shares_for(100_000, 100, 96, 0.01, 0.20, False) == 200
    assert shares_for(100_000, 100, 96, 0.01, 1.0, False) == 250
    assert shares_for(100_000, 100, 96, 0.01, 0.20, False, scale=0.5) == 100
    assert shares_for(1_000, 30_000, 29_000, 0.01, 0.20, True) == pytest.approx(0.00666666)
    assert shares_for(100_000, 100, 100, 0.01, 0.2, False) == 0


def test_time_exit_after_horizon() -> None:
    bars = make(flat(12))
    res = run({"A": bars}, buy_on(bars, WARM), FREE)
    t = res.trades.iloc[0]
    assert t["exit_reason"] == "time" and t["bars_held"] == 5
    # entered at the open of WARM+1, out at the open 5 bars later
    assert t["exit_date"] == bars["date"].iloc[WARM + 1 + 5]
    assert t["pnl"] == 0.0


def test_stop_first_when_both_hit() -> None:
    bars = make([(100, 101, 99, 100), (100, 101, 99, 100), (100, 110, 90, 100)] + flat(5))
    t = run({"A": bars}, buy_on(bars, WARM), FREE).trades.iloc[0]
    assert t["exit_reason"] == "sl" and t["exit_price"] == 96.0


def test_gap_through_stop_fills_at_open() -> None:
    bars = make([(100, 101, 99, 100), (100, 101, 99, 100), (90, 91, 85, 88)] + flat(5))
    t = run({"A": bars}, buy_on(bars, WARM), FREE).trades.iloc[0]
    assert t["exit_reason"] == "sl" and t["exit_price"] == 90.0  # worse than the 96 stop


def test_target_and_gap_above_target() -> None:
    bars = make([(100, 101, 99, 100), (100, 101, 99, 100), (101, 107, 100, 106)] + flat(5))
    t = run({"A": bars}, buy_on(bars, WARM), FREE).trades.iloc[0]
    assert t["exit_reason"] == "tp" and t["exit_price"] == 106.0
    bars = make([(100, 101, 99, 100), (100, 101, 99, 100), (110, 111, 109, 110)] + flat(5))
    t = run({"A": bars}, buy_on(bars, WARM), FREE).trades.iloc[0]
    assert t["exit_price"] == 110.0  # gapped above: the better open


def test_sell_signal_exits_next_open() -> None:
    bars = make(flat(2) + [(101, 102, 100, 101), (103, 104, 102, 103)] + flat(5))
    sig = pd.concat([buy_on(bars, WARM), buy_on(bars, WARM + 2, decision="SELL")])
    t = run({"A": bars}, sig, FREE).trades.iloc[0]
    assert t["exit_reason"] == "signal" and t["exit_date"] == bars["date"].iloc[WARM + 3]
    assert t["exit_price"] == 103.0


def test_hold_and_no_trade_do_nothing_but_stops_stay() -> None:
    bars = make(flat(2) + [(100, 101, 90, 95)] + flat(5))
    sig = pd.concat(
        [
            buy_on(bars, WARM),
            buy_on(bars, WARM + 1, decision="NO_TRADE"),
            buy_on(bars, WARM + 1, symbol="A", decision="HOLD"),
        ]
    )
    t = run({"A": bars}, sig, FREE).trades.iloc[0]
    assert t["exit_reason"] == "sl"


def test_costs_are_deducted_exactly() -> None:
    s = Settings(commission_bps=10, slippage_bps=5)
    bars = make(flat(12))
    res = run({"A": bars}, buy_on(bars, WARM), s)
    t = res.trades.iloc[0]
    buy, sell = 100 * 1.0005, 100 * 0.9995
    assert t["entry_price"] == pytest.approx(buy) and t["exit_price"] == pytest.approx(sell)
    q = t["quantity"]
    fees = 0.001 * q * (buy + sell)
    assert t["costs"] == pytest.approx(fees)
    assert t["pnl"] == pytest.approx(q * (sell - buy) - fees)
    assert res.equity["equity"].iloc[-1] == pytest.approx(100_000 + t["pnl"])
    assert res.costs["slippage"] == pytest.approx(q * 100 * 0.0005 * 2)


def test_equity_is_cash_plus_positions_every_day() -> None:
    bars = make(flat(2) + [(100 + i, 101 + i, 99 + i, 100 + i) for i in range(10)])
    res = run({"A": bars}, buy_on(bars, WARM), FREE)
    eq = res.equity
    np.testing.assert_allclose(eq["equity"], eq["cash"] + eq["positions_value"])
    assert (eq["exposure"] <= 1 + 1e-12).all() and (eq["cash"] >= -1e-9).all()


def test_liquidity_cap_is_logged() -> None:
    bars = make(flat(12), volume=50_000.0)  # ADV $5M → 1% = $50k → 500 shares, no cut
    assert run({"A": bars}, buy_on(bars, WARM), FREE).orders.empty
    bars = make(flat(12), volume=5_000.0)  # ADV $500k → $5k → 50 shares
    res = run({"A": bars}, buy_on(bars, WARM), FREE)
    assert res.trades.iloc[0]["quantity"] == 50
    assert res.orders.iloc[0]["reason"] == "liquidity"


def test_max_positions_and_exposure() -> None:
    bars = {s: make(flat(12)) for s in ("A", "B", "C")}
    sig = pd.concat([buy_on(bars[s], WARM, symbol=s) for s in bars])
    res = run(bars, sig, Settings(commission_bps=0, slippage_bps=0, max_positions=2))
    assert len(res.trades) == 2
    assert res.orders["reason"].tolist() == ["max_positions"]
    # exposure: 3 × 20% would be 60% > 50% cap → the third order is cut to the room left
    res = run(bars, sig, Settings(commission_bps=0, slippage_bps=0, max_gross_exposure=0.5))
    assert res.trades["quantity"].tolist() == [200, 200, 100]
    assert "exposure" in res.orders["reason"].tolist()


def test_size_scale_halves() -> None:
    bars = make(flat(12))
    res = run({"A": bars}, buy_on(bars, WARM, size_scale=0.5), FREE)
    assert res.trades.iloc[0]["quantity"] == 100


def test_crypto_trades_fractional_and_weekends() -> None:
    rows = [(30_000.0, 30_300.0, 29_700.0, 30_000.0)] * 40
    o, h, lo, c = map(np.array, zip(*rows, strict=True))
    bars = pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=40),
            "open": o,
            "high": h,
            "low": lo,
            "close": c,
            "volume": 1e12,
        }
    )
    res = run({"BTC": bars}, buy_on(bars, WARM, symbol="BTC"), FREE, {"BTC": "crypto"})
    q = res.trades.iloc[0]["quantity"]
    assert q != int(q) and q == pytest.approx(20_000 / 30_000, rel=1e-6)


def test_future_prices_do_not_change_the_past() -> None:
    base = flat(3) + [(100 + i % 3, 102 + i % 3, 98 + i % 3, 101) for i in range(20)]
    bars = make(base)
    sig = pd.concat([buy_on(bars, WARM + i) for i in (0, 8)])
    cut = bars["date"].iloc[WARM + 7]
    future = bars.copy()
    rng = np.random.default_rng(1)
    late = future["date"] > cut
    future.loc[late, ["open", "high", "low", "close"]] *= rng.uniform(0.5, 1.5, (late.sum(), 1))
    future["high"] = future[["open", "high", "low", "close"]].max(axis=1)
    future["low"] = future[["open", "high", "low", "close"]].min(axis=1)
    a, b = run({"A": bars}, sig, FREE), run({"A": future}, sig, FREE)
    pd.testing.assert_frame_equal(
        a.equity.loc[a.equity["date"] <= cut], b.equity.loc[b.equity["date"] <= cut]
    )
    done = a.trades.loc[a.trades["exit_date"] <= cut]
    pd.testing.assert_frame_equal(done, b.trades.loc[b.trades["exit_date"] <= cut])


def test_open_positions_closed_at_end() -> None:
    bars = make(flat(3))
    res = run({"A": bars}, buy_on(bars, WARM), FREE)
    assert res.trades.iloc[0]["exit_reason"] == "end"
    assert res.equity["n_positions"].iloc[-1] == 0


def test_buy_and_hold_with_a_later_listing() -> None:
    """An asset listed after the start keeps its half as cash until its first open (D59); the
    benchmark covers the whole period, not only the days when every asset has a price."""

    def frame(start: str, closes: list[float]) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "date": pd.bdate_range(start, periods=len(closes)),
                "open": closes,
                "high": closes,
                "low": closes,
                "close": closes,
                "volume": 1e6,
            }
        )

    a = frame("2024-01-01", [100, 110, 120, 130, 140])  # Mon–Fri
    b = frame("2024-01-04", [50, 60])  # listed on Thursday
    eq = buy_and_hold({"A": a, "B": b}, FREE, "2024-01-01").set_index("date")["equity"]
    assert eq.index[0] == pd.Timestamp("2024-01-01") and len(eq) == 5
    # Mon–Wed: 500 shares of A plus B's 50,000 in cash
    assert eq.loc["2024-01-03"] == pytest.approx(500 * 120 + 50_000)
    # Thu: B bought at 50 → 1,000 shares; Fri: 500 × 140 + 1,000 × 60
    assert eq.loc["2024-01-04"] == pytest.approx(500 * 130 + 1_000 * 50)
    assert eq.iloc[-1] == pytest.approx(500 * 140 + 1_000 * 60)


def test_buy_and_hold_matches_analytic_return() -> None:
    closes = [100, 105, 103, 110, 120]
    bars = pd.DataFrame(
        {
            "date": pd.bdate_range("2024-01-01", periods=5),
            "open": closes,
            "high": closes,
            "low": closes,
            "close": closes,
            "volume": 1e6,
        }
    )
    eq = buy_and_hold({"A": bars}, FREE, "2024-01-01")
    assert eq["equity"].iloc[-1] == pytest.approx(100_000 * 1.2)  # 1,000 shares, no costs
    s = Settings(commission_bps=10, slippage_bps=5)
    eq = buy_and_hold({"A": bars}, s, "2024-01-01")
    price = 100 * 1.0005
    q = math.floor(100_000 / (price * 1.001))
    assert eq["equity"].iloc[-1] == pytest.approx(100_000 - q * price * 1.001 + q * 120)


# ---------------------------------------------------------------- metrics and risk measures


def test_metric_functions_on_known_values() -> None:
    r = np.array([0.01, -0.02, 0.03, 0.0])
    assert sharpe(r, 252) == pytest.approx(math.sqrt(252) * 0.005 / np.std(r, ddof=1))
    assert sortino(r, 252) == pytest.approx(math.sqrt(252) * 0.005 / math.sqrt(0.0004 / 4))
    trades = pd.DataFrame(
        {
            "pnl": [100.0, -50.0, 30.0, -20.0],
            "return_pct": [0.1, -0.05, 0.03, -0.02],
            "bars_held": [5, 5, 2, 3],
        }
    )
    m = trade_metrics(trades)
    assert m["win_rate"] == 0.5 and m["profit_factor"] == pytest.approx(130 / 70)
    assert m["avg_trade_return"] == pytest.approx(0.015)
    eq = pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=3, freq="365D"),
            "equity": [100.0, 121.0, 110.0],
        }
    )
    em = equity_metrics(eq)
    assert em["total_return"] == pytest.approx(0.10)
    assert em["max_drawdown"] == pytest.approx(110 / 121 - 1)
    assert em["cagr"] == pytest.approx(1.1 ** (365.25 / 730) - 1)


def test_summary_of_a_run() -> None:
    bars = make(flat(12))
    res = run({"A": bars}, buy_on(bars, WARM), Settings())
    m = summarize(res)
    assert m["n_trades"] == 1 and m["total_costs"] > 0
    assert 0 < m["exposure"] < 1 and m["turnover"] == pytest.approx(0.4, rel=0.01)


def test_drawdown_and_volatility() -> None:
    np.testing.assert_allclose(drawdown([100, 120, 90, 130, 117]), [0, 0, -0.25, 0, -0.1])
    assert max_drawdown([100, 120, 90, 130]) == pytest.approx(-0.25)
    close = pd.Series(100 * np.exp(np.cumsum(np.tile([0.01, -0.01], 40))))
    assert historical_vol(close, 20) == pytest.approx(
        np.std(np.tile([0.01, -0.01], 10), ddof=1) * math.sqrt(252)
    )
    assert historical_vol(close, 20, "crypto") > historical_vol(close, 20)
    assert math.isnan(historical_vol(close.head(5), 20))
