"""Detector Layer 1: trailing robust z-scores, z*, S_z and the empirical reference."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from scipy.stats import norm

from app.data.types import QualityFlag
from app.manipulation.zscores import (
    MAD_SCALE,
    SIGNALS,
    ZReference,
    extreme_z,
    fit_reference,
    layer1,
    trailing_z,
    z_component,
    zscores,
)
from tests.helpers import make_bars


def test_robust_z_by_hand() -> None:
    window = [1.0, 2.0, 3.0, 4.0, 100.0]  # median 3, |dev| = 2 1 0 1 97 → MAD 1
    z = trailing_z([*window, 5.0], lookback=5)
    assert np.isnan(z[:4]).all()  # fewer than 80% of 5 bars: no baseline yet
    assert np.isfinite(z[4])  # 4 of 5 bars is enough
    assert z[5] == pytest.approx(MAD_SCALE * (5 - 3) / 1)


def test_current_bar_is_excluded_from_its_own_baseline() -> None:
    x = np.r_[np.random.default_rng(0).normal(size=60), 50.0]
    w = x[:60]
    expected = MAD_SCALE * (50 - np.median(w)) / np.median(np.abs(w - np.median(w)))
    assert trailing_z(x, 60)[60] == pytest.approx(expected)


def test_robust_baseline_ignores_an_earlier_outlier() -> None:
    rng = np.random.default_rng(1)
    x = rng.normal(size=121)
    x[100] = 40.0  # a huge spike inside the next bar's window
    x[120] = 4.0
    robust = trailing_z(x, 60)[120]
    classic = trailing_z(x, 60, method="classic")[120]
    assert robust > 3  # still clearly unusual
    assert classic < 2  # the spike inflated the standard deviation and hid it


def test_classic_z_by_hand() -> None:
    w = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    z = trailing_z(np.r_[w, 9.0], 5, method="classic")[5]
    assert z == pytest.approx((9 - w.mean()) / w.std(ddof=1))


def test_flat_windows() -> None:
    x = np.r_[np.full(10, 2.0), 2.0, 3.0]
    z = trailing_z(x, 10)
    assert np.isnan(z[10])  # identical window: no spread at all, so no z-score
    assert np.isnan(z[11])  # still an identical window (the 2.0 at t=10 joined it)
    mostly_flat = np.r_[np.full(8, 2.0), 1.0, 3.0, 5.0]  # MAD 0, mean |dev| 0.2
    assert trailing_z(mostly_flat, 10)[10] == pytest.approx(0.7979 * 3 / 0.2)


def test_missing_values_are_skipped_but_need_eighty_percent() -> None:
    x = np.r_[np.arange(10.0), 20.0]
    x_gappy = x.copy()
    x_gappy[[1, 4]] = np.nan  # 8 of 10 present: still enough
    assert np.isfinite(trailing_z(x_gappy, 10)[10])
    x_gappy[7] = np.nan  # 7 of 10: not enough
    assert np.isnan(trailing_z(x_gappy, 10)[10])


def test_invalid_arguments() -> None:
    with pytest.raises(ValueError):
        trailing_z([1.0, 2.0], lookback=1)
    with pytest.raises(ValueError, match="method"):
        trailing_z(np.arange(30.0), 5, method="banana")  # type: ignore[arg-type]
    assert trailing_z([], 5).size == 0


# ---------------------------------------------------------------- per-asset signals


@pytest.fixture(scope="module")
def bars() -> pd.DataFrame:
    return make_bars(300, seed=11)


def test_signals_and_spike_detection(bars: pd.DataFrame) -> None:
    spiked = bars.copy()
    spiked.loc[200, "volume"] *= 20
    spiked.loc[200, "close"] *= 1.2
    spiked.loc[200, "high"] = spiked.loc[200, "close"] * 1.01
    z = zscores(spiked, 60)
    assert list(z.columns) == list(SIGNALS)
    assert z.at[200, "z_vol"] > 4  # synthetic volumes are very dispersed (1k–100k)
    assert z.at[200, "z_ret"] > 5
    assert z.at[200, "z_range"] > 3
    # a one-day pump that reverts the next day: the next return is just as unusual the other
    # way, and the 5-day return flags the jump in and, five bars later, the jump out
    assert z.at[201, "z_ret"] < -5
    assert z.at[200, "z_ret5"] > 3 and z.at[205, "z_ret5"] < -3
    assert extreme_z(z).loc[200:201].gt(5).all()
    assert zscores(bars, 60).iloc[61:].notna().all().all()


@settings(max_examples=20, deadline=None)
@given(cut=st.integers(min_value=1, max_value=299))
def test_no_look_ahead(bars: pd.DataFrame, cut: int) -> None:
    full = zscores(bars, 60)
    np.testing.assert_allclose(zscores(bars.iloc[:cut], 60), full.iloc[:cut], equal_nan=True)


def test_scale_invariance(bars: pd.DataFrame) -> None:
    scaled = bars.copy()
    scaled[["open", "high", "low", "close"]] *= 37.0
    scaled["volume"] *= 1_000.0
    np.testing.assert_allclose(zscores(scaled), zscores(bars), rtol=1e-6, equal_nan=True)


def test_gap_restarts_the_baseline(bars: pd.DataFrame) -> None:
    gapped = bars.assign(quality_flags=0)
    gapped.loc[150, "quality_flags"] = int(QualityFlag.AFTER_GAP)
    z = zscores(gapped, 60)
    assert z.iloc[150:198].isna().all().all()  # fewer than 48 of 60 bars since the gap
    np.testing.assert_allclose(z.iloc[150:], zscores(bars.iloc[150:], 60), equal_nan=True)


def test_zero_volume_and_zero_range_are_left_out() -> None:
    b = make_bars(120, seed=2)
    b.loc[100, "volume"] = 0.0
    b.loc[101, ["open", "high", "low", "close"]] = b.loc[100, "close"]
    z = zscores(b, 60)
    assert np.isnan(z.at[100, "z_vol"]) and np.isnan(z.at[101, "z_range"])
    assert np.isfinite(z.loc[102:, ["z_vol", "z_range"]].to_numpy()).all()


# ---------------------------------------------------------------- z* and S_z


def test_extreme_z_takes_the_right_sides() -> None:
    z = pd.DataFrame(
        {
            "z_ret": [-4.0, 1.0, np.nan],
            "z_vol": [-6.0, 2.0, np.nan],  # low volume is not suspicious
            "z_range": [1.0, -9.0, np.nan],  # nor is a narrow range
            "z_ret5": [0.5, -3.0, np.nan],
        }
    )
    star = extreme_z(z)
    assert star.iloc[0] == 4.0
    assert star.iloc[1] == 3.0
    assert np.isnan(star.iloc[2])


def test_normal_mapping() -> None:
    z = pd.DataFrame({k: [0.0, 2.0, 3.0] for k in SIGNALS})
    s = z_component(z)
    np.testing.assert_allclose(s, [0.0, 2 * norm.cdf(2) - 1, 2 * norm.cdf(3) - 1])


def test_reference_percentiles() -> None:
    ref = ZReference.fit(np.arange(1_000, dtype=float))
    np.testing.assert_allclose(ref.percentile([-5, 0, 499.5, 999, 5_000]), [0, 0, 0.5, 1, 1])
    assert np.isnan(ref.percentile([np.nan])[0])
    with pytest.raises(ValueError):
        ZReference.fit(np.arange(10.0))


def test_reference_with_many_ties() -> None:
    ref = ZReference.fit(np.r_[np.zeros(900), np.arange(1.0, 101.0)])
    assert ref.percentile([0.0])[0] == pytest.approx(0.9, abs=1e-3)  # top of the tie


def test_layer1_with_reference(bars: pd.DataFrame) -> None:
    until = bars["date"].iloc[200]
    ref = fit_reference({"A": bars}, until=until)
    assert ref.n == extreme_z(zscores(bars, 60)).loc[:200].notna().sum()
    out = layer1(bars, 60, reference=ref)
    assert list(out.columns) == [*SIGNALS, "z_star", "s_z"]
    s = out["s_z"].dropna()
    assert s.between(0, 1).all()
    np.testing.assert_allclose(s, ref.percentile(out.loc[s.index, "z_star"]))
    assert out["s_z"].isna().equals(out["z_star"].isna())
