"""Model-free strategies on global index funds."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.backtesting import fund_strategies as fs
from app.core.exceptions import InsufficientData
from tests.helpers import make_bars, write_csv_dir
from tests.test_global_funds import LONDON, NIFTY, _ingest

FREE = fs.Costs(0, 0)


def bars(close: list[float], volume: list[float] | None = None) -> pd.DataFrame:
    days = pd.bdate_range("2014-01-01", periods=len(close))
    return pd.DataFrame({"date": days, "close": close, "volume": volume or [1000.0] * len(close)})


def test_a_decision_fills_at_the_next_close() -> None:
    want = np.array([False, True, True, False, False])
    r = fs.simulate(bars([10, 10, 20, 30, 15]), want, 1, 100, FREE)
    # wanted at close 2, bought at close 3 (20): 5 shares; unwanted at close 4, sold at close 5 (15)
    assert r.equity["equity"].tolist() == [100, 100, 100, 150, 75]
    assert r.trades == 2 and r.invested == pytest.approx(2 / 4)


def test_costs_whole_shares_and_days_without_volume() -> None:
    want = np.ones(4, dtype=bool)
    r = fs.simulate(bars([10, 10, 10, 10], [1, 0, 1, 1]), want, 1, 105, fs.Costs(0.01, 0.01))
    # no volume on day 2, so bought on day 3 at 10.1 + 1% commission: 10 whole shares
    assert r.trades == 1 and r.invested == pytest.approx(2 / 3)
    assert r.costs == pytest.approx(10 * 0.1 + 101 * 0.01)
    assert r.equity["equity"].iloc[-1] == pytest.approx(105 - r.costs)


def test_idle_cash_can_earn_interest() -> None:
    r = fs.simulate(bars([10.0] * 262), np.zeros(262, dtype=bool), 1, 100, fs.Costs(0, 0, 0.05))
    assert r.trades == 0 and r.equity["equity"].iloc[-1] == pytest.approx(105, abs=0.05)


def test_rules_use_only_past_closes() -> None:
    close = make_bars(400)["close"].to_numpy()
    changed = close.copy()
    changed[300:] *= 3
    for rule in fs.RULES:
        before, after = fs.wanted(close, rule), fs.wanted(changed, rule)
        assert (before[:300] == after[:300]).all()
        assert rule == "hold" or not before[:199].any()  # no 200-day average yet


def test_free_trading_matches_an_independent_calculation() -> None:
    b = make_bars(900, start="2013-01-01", seed=3)
    b["volume"] = 1000.0
    for rule in ("sma200", "cross"):
        got = fs.compare(b, 1e12, FREE)[rule]["metrics"]["total_return"]
        want = pd.Series(fs.wanted(b["close"].to_numpy(), rule))
        earned = b["close"].pct_change().where(want.shift(2, fill_value=False), 0)
        first = int((b["date"] < "2014-01-01").sum())
        assert got == pytest.approx((1 + earned.iloc[first + 1 :]).prod() - 1, rel=1e-6)


def test_period_starts_no_earlier_than_allowed() -> None:
    b = make_bars(900, start="2013-01-01")
    found = fs.compare(b, 1000, FREE, date(2010, 1, 1))
    assert found["hold"]["run"].equity["date"].iloc[1] == pd.Timestamp("2014-01-01")
    with pytest.raises(InsufficientData):
        fs.compare(make_bars(400), 1000, FREE)


def test_growth_gap_sees_a_steady_difference_and_none_between_twins() -> None:
    b = make_bars(600)[["date", "close"]].rename(columns={"close": "equity"})
    better = b.assign(equity=b["equity"] * np.exp(0.0005 * np.arange(600)))
    gap, lo, hi = fs.growth_gap(better, b)
    assert lo > 0 and gap == pytest.approx(lo) == pytest.approx(hi)
    assert fs.growth_gap(b, b) == (0, 0, 0)


def test_backtest_endpoint(client: TestClient, tmp_path: Path) -> None:
    frames = {
        "SPY": make_bars(500, start="2024-01-02"),
        NIFTY: make_bars(900, start="2023-01-02", seed=1, price=250),
        LONDON: make_bars(300, start="2025-06-02", price=900),
    }
    write_csv_dir(tmp_path / "csv", frames)
    _ingest(tmp_path / "csv", list(frames))
    body = client.get(f"/api/v1/funds/{NIFTY}/backtest").json()
    assert body["currency"] == "INR" and body["follows"] == "Nifty 50"
    assert body["includes_dividends"] is True and body["meta"]["data_nature"] == "simulated"
    assert [r["rule"] for r in body["rules"]] == ["hold", "sma200", "cross"]
    assert body["rules"][0]["gap"] is None and body["rules"][1]["gap_low"] is not None
    for r in body["rules"]:
        curve = body["equity"][r["rule"]]
        assert len(curve) == len(body["dates"]) and curve[0] == body["initial_capital"]
        assert curve[-1] == pytest.approx(r["final_value"])
    shorter = client.get(f"/api/v1/funds/{NIFTY}/backtest?years=2").json()
    assert shorter["start"] > body["start"] and shorter["end"] == body["end"]

    def code(url: str) -> str:
        return str(client.get(f"/api/v1/funds/{url}").json()["error"]["code"])

    assert code("SPY/backtest") == "INVALID_PARAMETER"  # not one of the global funds
    assert code(f"{LONDON}/backtest") == "INSUFFICIENT_DATA"
    assert client.get("/api/v1/funds/NOPE/backtest").status_code == 404
