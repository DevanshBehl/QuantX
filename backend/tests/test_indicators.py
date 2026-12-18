"""Indicators: checked against two independent references, plus invariants.

1. A plain-Python loop written straight from the textbook definition (exact match).
2. The `ta` library. SMA, Bollinger and ATR use the same seeding as ta, so they match exactly.
   ta seeds EMA/RSI from the first value instead of an n-period average; the two converge
   geometrically, so they must agree within 1e-6 after a burn-in.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from ta.momentum import RSIIndicator
from ta.trend import MACD, EMAIndicator, SMAIndicator
from ta.volatility import AverageTrueRange, BollingerBands

from app.features import indicators as ind
from tests.helpers import make_bars

TOL = 1e-6
BURN_IN = 300  # (1 − 1/14)^300 ≈ 2e-10: seeding differences have vanished


@pytest.fixture(scope="module")
def bars() -> pd.DataFrame:
    return make_bars(1_000, seed=7)


# ---------------------------------------------------------------- textbook loops


def loop_ema(x: list[float], n: int) -> list[float]:
    out = [math.nan] * len(x)
    if len(x) < n:
        return out
    out[n - 1] = sum(x[:n]) / n
    a = 2 / (n + 1)
    for t in range(n, len(x)):
        out[t] = out[t - 1] + a * (x[t] - out[t - 1])
    return out


def loop_rsi(x: list[float], n: int) -> list[float]:
    out = [math.nan] * len(x)
    gains = [max(x[t] - x[t - 1], 0.0) for t in range(1, len(x))]
    losses = [max(x[t - 1] - x[t], 0.0) for t in range(1, len(x))]
    ag, al = sum(gains[:n]) / n, sum(losses[:n]) / n
    for t in range(n, len(x)):
        if t > n:
            ag = (ag * (n - 1) + gains[t - 1]) / n
            al = (al * (n - 1) + losses[t - 1]) / n
        out[t] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


def loop_atr(h: list[float], lo: list[float], c: list[float], n: int) -> list[float]:
    tr = [h[0] - lo[0]] + [
        max(h[t] - lo[t], abs(h[t] - c[t - 1]), abs(lo[t] - c[t - 1])) for t in range(1, len(c))
    ]
    out = [math.nan] * len(c)
    out[n - 1] = sum(tr[:n]) / n
    for t in range(n, len(c)):
        out[t] = (out[t - 1] * (n - 1) + tr[t]) / n
    return out


def _same(a: pd.Series | list[float], b: pd.Series | list[float], tol: float = 1e-10) -> None:
    np.testing.assert_allclose(np.asarray(a, float), np.asarray(b, float), rtol=tol, atol=tol)


# ---------------------------------------------------------------- textbook reference


@pytest.mark.parametrize("n", [5, 12, 26])
def test_ema_matches_textbook_loop(bars: pd.DataFrame, n: int) -> None:
    _same(ind.ema(bars["close"], n), loop_ema(bars["close"].tolist(), n))


@pytest.mark.parametrize("n", [2, 14])
def test_rsi_matches_wilder_loop(bars: pd.DataFrame, n: int) -> None:
    _same(ind.rsi(bars["close"], n), loop_rsi(bars["close"].tolist(), n))


def test_atr_matches_wilder_loop(bars: pd.DataFrame) -> None:
    h, lo, c = (bars[k].tolist() for k in ("high", "low", "close"))
    _same(ind.atr(bars["high"], bars["low"], bars["close"], 14), loop_atr(h, lo, c, 14))


def test_macd_signal_is_ema9_of_macd_line(bars: pd.DataFrame) -> None:
    m = ind.macd(bars["close"])
    line = m["macd"].iloc[25:].tolist()  # MACD line exists from row 25
    _same(m["macd_signal"].iloc[25:], loop_ema(line, 9))
    _same(m["macd_hist"], m["macd"] - m["macd_signal"])


def test_rsi_known_value() -> None:
    # 14 alternating moves of +1 / −1 starting from a rise: 7 gains, 7 losses → RSI exactly 50.
    close = pd.Series([10.0 + (i % 2) for i in range(15)])
    assert ind.rsi(close, 14).iloc[14] == pytest.approx(50.0)


# ---------------------------------------------------------------- ta oracle


def test_sma_matches_ta(bars: pd.DataFrame) -> None:
    for n in (20, 50):
        _same(ind.sma(bars["close"], n), SMAIndicator(bars["close"], n).sma_indicator(), TOL)


def test_bollinger_matches_ta(bars: pd.DataFrame) -> None:
    ref = BollingerBands(bars["close"], 20, 2)
    ours = ind.bollinger(bars["close"])
    _same(ours["bb_mid"], ref.bollinger_mavg(), TOL)
    _same(ours["bb_upper"], ref.bollinger_hband(), TOL)
    _same(ours["bb_lower"], ref.bollinger_lband(), TOL)
    _same(ours["bb_pctb"], ref.bollinger_pband(), TOL)
    _same(ours["bb_width"], ref.bollinger_wband() / 100, TOL)  # ta reports width in percent


def test_atr_matches_ta(bars: pd.DataFrame) -> None:
    ref = AverageTrueRange(bars["high"], bars["low"], bars["close"], 14).average_true_range()
    ours = ind.atr(bars["high"], bars["low"], bars["close"], 14)
    _same(ours.iloc[13:], ref.iloc[13:], TOL)  # ta writes 0 instead of NaN during warm-up


@pytest.mark.parametrize("n", [12, 26])
def test_ema_converges_to_ta(bars: pd.DataFrame, n: int) -> None:
    ref = EMAIndicator(bars["close"], n).ema_indicator()
    _same(ind.ema(bars["close"], n).iloc[BURN_IN:], ref.iloc[BURN_IN:], TOL)


def test_rsi_converges_to_ta(bars: pd.DataFrame) -> None:
    ref = RSIIndicator(bars["close"], 14).rsi()
    _same(ind.rsi(bars["close"], 14).iloc[BURN_IN:], ref.iloc[BURN_IN:], TOL)


def test_macd_converges_to_ta(bars: pd.DataFrame) -> None:
    ref = MACD(bars["close"])
    ours = ind.macd(bars["close"]).iloc[BURN_IN:]
    _same(ours["macd"], ref.macd().iloc[BURN_IN:], TOL)
    _same(ours["macd_signal"], ref.macd_signal().iloc[BURN_IN:], TOL)
    _same(ours["macd_hist"], ref.macd_diff().iloc[BURN_IN:], TOL)


# ---------------------------------------------------------------- warm-up and edge cases


def test_warm_up_rows_are_nan_and_then_complete(bars: pd.DataFrame) -> None:
    out = ind.compute_indicators(bars)
    first_valid = {
        "sma_20": 19, "sma_50": 49, "ema_12": 11, "ema_26": 25, "rsi_14": 14,
        "macd": 25, "macd_signal": 33, "macd_hist": 33,
        "bb_mid": 19, "bb_upper": 19, "bb_lower": 19, "bb_pctb": 19, "bb_width": 19,
        "atr_14": 13,
    }  # fmt: skip
    assert set(first_valid) == set(out.columns)
    for col, k in first_valid.items():
        assert out[col].iloc[:k].isna().all(), f"{col} has values during warm-up"
        assert out[col].iloc[k:].notna().all(), f"{col} has gaps after warm-up"


def test_too_short_series_gives_all_nan() -> None:
    out = ind.compute_indicators(make_bars(10))
    assert out[["sma_20", "rsi_14", "macd_signal"]].isna().all().all()


def test_rsi_extremes() -> None:
    up = pd.Series(np.arange(1.0, 31.0))
    assert (ind.rsi(up).dropna() == 100).all()
    assert (ind.rsi(up[::-1].reset_index(drop=True)).dropna() == 0).all()
    assert (ind.rsi(pd.Series([5.0] * 30)).dropna() == 50).all()


def test_flat_prices_give_zero_width_band_and_no_pctb() -> None:
    bb = ind.bollinger(pd.Series([5.0] * 30))
    assert (bb["bb_width"].dropna() == 0).all()
    assert bb["bb_pctb"].isna().all()


def test_nan_input_rejected() -> None:
    s = make_bars(30)["close"]
    s.iloc[10] = np.nan
    with pytest.raises(ValueError, match="NaN"):
        ind.sma(s, 5)


def test_bad_parameters_rejected() -> None:
    s = make_bars(40)["close"]
    with pytest.raises(ValueError):
        ind.ema(s, 0)
    with pytest.raises(ValueError):
        ind.macd(s, fast=26, slow=12)


# ---------------------------------------------------------------- invariants


@settings(max_examples=60, deadline=None)
@given(st.integers(60, 400), st.integers(0, 10_000), st.floats(0.005, 0.08))
def test_invariants_hold_for_any_series(n: int, seed: int, vol: float) -> None:
    rng = np.random.default_rng(seed)
    b = make_bars(n, seed=seed)
    b["close"] = 50 * np.exp(np.cumsum(rng.normal(0, vol, n)))
    b["high"] = np.maximum(b["high"], b["close"])
    b["low"] = np.minimum(b["low"], b["close"])
    out = ind.compute_indicators(b)
    r = out["rsi_14"].dropna()
    assert ((r >= 0) & (r <= 100)).all()
    assert (out["atr_14"].dropna() >= 0).all()
    bb = out[["bb_upper", "bb_mid", "bb_lower"]].dropna()
    assert ((bb["bb_upper"] >= bb["bb_mid"]) & (bb["bb_mid"] >= bb["bb_lower"])).all()


@settings(max_examples=40, deadline=None)
@given(st.integers(0, 10_000), st.integers(40, 199))
def test_no_look_ahead(seed: int, cut: int) -> None:
    """Values up to row t are identical whether or not later rows exist."""
    full = make_bars(200, seed=seed)
    a = ind.compute_indicators(full).iloc[:cut]
    b = ind.compute_indicators(full.iloc[:cut])
    pd.testing.assert_frame_equal(a, b, check_exact=False, rtol=1e-12, atol=1e-12)


def test_scale_free_indicators_ignore_price_level(bars: pd.DataFrame) -> None:
    scaled = bars.assign(**{k: bars[k] * 37.0 for k in ("open", "high", "low", "close")})
    a, b = ind.compute_indicators(bars), ind.compute_indicators(scaled)
    for col in ("rsi_14", "bb_pctb", "bb_width"):
        _same(a[col], b[col], 1e-9)
    for col in ("sma_20", "ema_12", "atr_14", "macd"):  # these scale with price
        _same(a[col] * 37.0, b[col], 1e-9)
