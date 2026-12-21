"""Model features: definitions, causality, scale-freeness, warm-up, gaps, market context."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.data.types import QualityFlag
from app.features.market_features import (
    ASSET_FEATURES,
    MARKET_FEATURES,
    WARM_UP,
    asset_features,
    attach_market_context,
    market_context,
    segment_ids,
)
from tests.helpers import make_bars

COLS = list(ASSET_FEATURES)


@pytest.fixture(scope="module")
def bars() -> pd.DataFrame:
    return make_bars(400, seed=3)


@pytest.fixture(scope="module")
def feats(bars: pd.DataFrame) -> pd.DataFrame:
    return asset_features(bars)


def assert_same(a: pd.DataFrame, b: pd.DataFrame, rtol: float = 1e-9) -> None:
    np.testing.assert_allclose(a.to_numpy(), b.to_numpy(), rtol=rtol, atol=1e-12, equal_nan=True)


# ---------------------------------------------------------------- definitions


def test_columns_and_index(bars: pd.DataFrame, feats: pd.DataFrame) -> None:
    assert list(feats.columns) == COLS
    assert feats.index.equals(bars.index)
    assert len(set(ASSET_FEATURES) | set(MARKET_FEATURES)) == 32


def test_simple_definitions(bars: pd.DataFrame, feats: pd.DataFrame) -> None:
    c, o, h, lo = bars["close"], bars["open"], bars["high"], bars["low"]
    t = 150
    assert feats.at[t, "logret_1"] == pytest.approx(np.log(c[t] / c[t - 1]))
    assert feats.at[t, "ret_5"] == pytest.approx(np.log(c[t] / c[t - 5]))
    assert feats.at[t, "mom_10"] == pytest.approx(c[t] / c[t - 10] - 1)
    assert feats.at[t, "sma_ratio_20"] == pytest.approx(c[t] / c[t - 19 : t + 1].mean() - 1)
    assert feats.at[t, "gap"] == pytest.approx(o[t] / c[t - 1] - 1)
    assert feats.at[t, "hl_range"] == pytest.approx((h[t] - lo[t]) / c[t])
    r = np.log(c / c.shift(1))[t - 19 : t + 1]
    assert feats.at[t, "hv_20"] == pytest.approx(r.std() * np.sqrt(252))
    v = bars["volume"]
    assert feats.at[t, "vol_chg_1"] == pytest.approx(np.log(v[t] / v[t - 1]))
    assert feats.at[t, "vol_ratio_20"] == pytest.approx(v[t] / v[t - 19 : t + 1].mean())
    lv = np.log(v[t - 19 : t + 1])
    assert feats.at[t, "vol_z_20"] == pytest.approx((lv.iloc[-1] - lv.mean()) / lv.std())


def test_ranges(feats: pd.DataFrame) -> None:
    f = feats.dropna()
    assert f["rsi_14"].between(0, 1).all()
    assert f["pv_corr_20"].between(-1, 1).all()
    assert (f[["hv_10", "hv_20", "hv_60", "atr_pct_14", "bb_width", "hl_range"]] >= 0).all().all()


def test_obv_slope_of_a_steady_uptrend_is_one() -> None:
    """Rising every day on constant volume V: OBV grows by V per bar, so slope / mean V = 1."""
    b = make_bars(80)
    b["close"] = 100 * 1.001 ** np.arange(80)
    b["volume"] = 5_000.0
    assert asset_features(b)["obv_slope_20"].iloc[19:].to_numpy() == pytest.approx(1.0)


# ---------------------------------------------------------------- causality and scale


@settings(max_examples=25, deadline=None)
@given(cut=st.integers(min_value=1, max_value=399))
def test_no_look_ahead(bars: pd.DataFrame, feats: pd.DataFrame, cut: int) -> None:
    """Deleting every row after `cut` changes nothing at or before it (plan §11.3)."""
    assert_same(asset_features(bars.iloc[:cut]), feats.iloc[:cut])


def test_price_scale_invariance(bars: pd.DataFrame, feats: pd.DataFrame) -> None:
    scaled = bars.copy()
    scaled[["open", "high", "low", "close"]] *= 37.0
    assert_same(asset_features(scaled), feats, rtol=1e-7)


def test_volume_scale_invariance(bars: pd.DataFrame, feats: pd.DataFrame) -> None:
    scaled = bars.copy()
    scaled["volume"] *= 1_000.0
    assert_same(asset_features(scaled), feats, rtol=1e-7)


# ---------------------------------------------------------------- warm-up, gaps, zeros


def test_warm_up(feats: pd.DataFrame) -> None:
    assert feats.iloc[WARM_UP - 1].isna().any()  # hv_60 needs 61 bars
    assert feats.iloc[WARM_UP:].notna().all().all()


def test_gap_restarts_warm_up(bars: pd.DataFrame, feats: pd.DataFrame) -> None:
    gapped = bars.copy()
    gapped["quality_flags"] = 0
    gapped.loc[200, "quality_flags"] = int(QualityFlag.AFTER_GAP | QualityFlag.EXTREME_RETURN)
    out = asset_features(gapped)
    assert segment_ids(gapped).tolist() == [0] * 200 + [1] * 200
    assert_same(out.iloc[:200], feats.iloc[:200])  # before the gap: unchanged
    after = asset_features(bars.iloc[200:])  # after: as if the series started there
    assert_same(out.iloc[200:], after)
    assert out.iloc[200:260].isna().any(axis=1).all()


def test_other_flags_do_not_split(bars: pd.DataFrame, feats: pd.DataFrame) -> None:
    flagged = bars.copy()
    flagged["quality_flags"] = int(QualityFlag.EXTREME_RETURN)
    assert_same(asset_features(flagged), feats)


def test_zero_volume_stays_finite() -> None:
    b = make_bars(120, seed=1)
    b.loc[[70, 71, 90], "volume"] = 0.0
    f = asset_features(b)
    values = f.iloc[WARM_UP:].to_numpy()
    assert not np.isinf(values).any()
    assert np.isfinite(f.loc[70:72, "vol_chg_1"]).all()  # ε applies around a zero
    assert f.at[71, "vol_ratio_20"] == 0.0  # today's zero vs a baseline that excludes zeros


def test_short_and_empty_input() -> None:
    assert asset_features(make_bars(10)).isna().any(axis=1).all()
    empty = asset_features(make_bars(0))
    assert list(empty.columns) == COLS and empty.empty


# ---------------------------------------------------------------- market context


def test_market_context_matches_benchmark_features() -> None:
    spy = make_bars(120, seed=9)
    ctx = market_context(spy)
    f = asset_features(spy)
    assert list(ctx.columns) == ["date", *MARKET_FEATURES]
    np.testing.assert_allclose(ctx["spy_ret_5"], f["ret_5"], equal_nan=True)
    np.testing.assert_allclose(ctx["spy_hv_20"], f["hv_20"], equal_nan=True)


def test_as_of_join_uses_latest_known_benchmark_day() -> None:
    """Crypto on a weekend gets Friday's SPY values; nothing from later SPY days."""
    spy = make_bars(120, start="2024-01-01", freq="B", seed=9)
    ctx = market_context(spy)
    crypto_days = pd.Series(pd.date_range("2024-03-01", "2024-03-31", freq="D"), index=range(31))
    out = attach_market_context(crypto_days, ctx)
    assert out.index.equals(crypto_days.index)
    by_date = ctx.set_index("date")
    for i, d in crypto_days.items():
        known = by_date.loc[by_date.index <= d].iloc[-1]
        assert out.at[i, "spy_ret_5"] == pytest.approx(known["spy_ret_5"])
    sat = crypto_days[crypto_days == pd.Timestamp("2024-03-02")].index[0]
    fri = by_date.loc[pd.Timestamp("2024-03-01")]
    assert out.at[sat, "spy_hv_20"] == pytest.approx(fri["spy_hv_20"])


def test_as_of_join_before_benchmark_starts_is_missing() -> None:
    ctx = market_context(make_bars(80, start="2024-06-03"))
    out = attach_market_context(pd.Series(pd.to_datetime(["2024-01-05", "2024-12-02"])), ctx)
    assert out.iloc[0].isna().all()
    assert out.iloc[1].notna().all()


def test_as_of_join_keeps_input_order() -> None:
    ctx = market_context(make_bars(120, start="2024-01-01"))
    dates = pd.Series(pd.to_datetime(["2024-05-01", "2024-04-01", "2024-05-01"]))
    out = attach_market_context(dates, ctx)
    assert out.iloc[0].tolist() == out.iloc[2].tolist()
    assert out.iloc[0].tolist() != out.iloc[1].tolist()
