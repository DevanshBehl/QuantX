"""Detector Layer 3 (Isolation Forest) and the synthetic pump-and-dump injector."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.core.constants import SYNTHETIC_PREFIX
from app.features.market_features import asset_features
from app.manipulation.isolation_forest import IF_INPUTS, IsolationLayer, score_by_year
from app.manipulation.synthetic import (
    RANGES,
    PumpDump,
    inject,
    make_events,
    price_factors,
    sample_event,
)
from app.manipulation.zscores import zscores
from tests.helpers import make_bars

# ---------------------------------------------------------------- synthetic injector


def test_price_factors_shape() -> None:
    e = PumpDump(run_up=1.0, pump_days=2, volume_mult=5, retrace=0.5, dump_days=2)
    f = price_factors(e, n_after=3)
    np.testing.assert_allclose(f, [np.sqrt(2), 2.0, np.sqrt(2 * 1.5), 1.5, 1.5, 1.5, 1.5])


def test_inject_writes_the_event_and_keeps_bars_valid() -> None:
    b = make_bars(200, seed=3)
    e = PumpDump(run_up=0.5, pump_days=3, volume_mult=10, retrace=0.8, dump_days=4)
    out = inject(b, 100, e)
    pd.testing.assert_frame_equal(out.iloc[:100], b.iloc[:100])  # history untouched
    assert out.at[102, "close"] / b.at[102, "close"] == pytest.approx(1.5)
    assert out.at[106, "close"] / b.at[106, "close"] == pytest.approx(1 + 0.5 * 0.2)
    ratio_after = out.loc[107:, "close"] / b.loc[107:, "close"]
    np.testing.assert_allclose(ratio_after, 1.1)  # the rest continues from the new level
    np.testing.assert_allclose(out.loc[100:102, "volume"], np.round(b.loc[100:102, "volume"] * 10))
    assert (out["high"] >= out[["open", "close"]].max(axis=1) - 1e-9).all()
    assert (out["low"] <= out[["open", "close"]].min(axis=1) + 1e-9).all()
    assert (out["low"] > 0).all()


def test_inject_rejects_events_that_do_not_fit() -> None:
    b = make_bars(50)
    e = PumpDump(0.5, 3, 5, 0.5, 5)
    with pytest.raises(ValueError):
        inject(b, 45, e)
    with pytest.raises(ValueError):
        inject(b, 0, e)
    with pytest.raises(ValueError):
        PumpDump(0.5, 0, 5, 0.5, 5)
    with pytest.raises(ValueError):
        PumpDump(0.5, 3, 5, 1.5, 5)


def test_sampled_events_stay_in_the_plans_ranges() -> None:
    rng = np.random.default_rng(0)
    for _ in range(300):
        e = sample_event(rng)
        assert RANGES["run_up"][0] <= e.run_up <= RANGES["run_up"][1]
        assert RANGES["volume_mult"][0] <= e.volume_mult <= RANGES["volume_mult"][1]
        assert RANGES["retrace"][0] <= e.retrace <= RANGES["retrace"][1]
        assert 1 <= e.pump_days <= 5 and 1 <= e.dump_days <= 10


def test_make_events_labels_everything_as_synthetic() -> None:
    bars = {"AAA": make_bars(400, seed=1), "BBB": make_bars(400, seed=2), "TINY": make_bars(50)}
    series, events = make_events(bars, per_asset=2, seed=7)
    assert len(series) == 4 and len(events) == 4  # TINY is too short
    assert all(s.startswith(SYNTHETIC_PREFIX) for s in series)
    assert (events["label_source"] == "synthetic").all()
    assert set(events["source_symbol"]) == {"AAA", "BBB"}
    assert (events["start"] >= 130).all()
    again, events2 = make_events(bars, per_asset=2, seed=7)
    pd.testing.assert_frame_equal(events, events2)  # seeded


# ---------------------------------------------------------------- isolation forest


def if_frame(n_assets: int = 4, n: int = 1_100, start: str = "2015-01-01") -> pd.DataFrame:
    parts = []
    for i in range(n_assets):
        b = make_bars(n, start=start, seed=i)
        part = pd.concat([asset_features(b), zscores(b)], axis=1)
        parts.append(part.assign(date=b["date"].to_numpy(), symbol=f"A{i}"))
    return pd.concat(parts, ignore_index=True)


@pytest.fixture(scope="module")
def frame() -> pd.DataFrame:
    return if_frame()


def test_fit_uses_only_the_window(frame: pd.DataFrame) -> None:
    start, end = pd.Timestamp("2015-01-01"), pd.Timestamp("2017-01-01")
    layer = IsolationLayer.fit(frame, start, end)
    window = frame[(frame["date"] >= start) & (frame["date"] < end)]
    assert layer.n_train == window[list(IF_INPUTS)].dropna().shape[0]
    assert layer.train_end == end


def test_scores_and_percentiles(frame: pd.DataFrame) -> None:
    layer = IsolationLayer.fit(frame, pd.Timestamp("2015-01-01"), pd.Timestamp("2017-01-01"))
    out = layer.score(frame)
    assert out["s_if"].dropna().between(0, 1).all()
    assert out["s_if"].isna().equals(frame[list(IF_INPUTS)].isna().any(axis=1))
    odd = frame.dropna(subset=list(IF_INPUTS)).iloc[[500]].copy()
    odd[["z_ret", "z_vol", "z_range", "z_ret5"]] = [9.0, 8.0, 7.0, 9.0]
    odd["vol_ratio_20"] = 12.0
    assert layer.score(odd)["s_if"].iloc[0] > 0.99  # far outside the training data
    assert np.isnan(layer.percentile([np.nan])[0])


def test_fit_is_seeded(frame: pd.DataFrame) -> None:
    a = IsolationLayer.fit(frame, pd.Timestamp("2015-01-01"), pd.Timestamp("2017-01-01"), 3)
    b = IsolationLayer.fit(frame, pd.Timestamp("2015-01-01"), pd.Timestamp("2017-01-01"), 3)
    np.testing.assert_array_equal(a.raw_score(frame), b.raw_score(frame))


def test_too_little_data_is_refused(frame: pd.DataFrame) -> None:
    with pytest.raises(ValueError, match="needs"):
        IsolationLayer.fit(frame, pd.Timestamp("2015-01-01"), pd.Timestamp("2015-03-01"))


def test_score_by_year_only_uses_earlier_years(frame: pd.DataFrame) -> None:
    out = score_by_year(frame, window_years=3)
    years = pd.to_datetime(frame["date"]).dt.year
    assert out.loc[years == 2015, "s_if"].isna().all()  # nothing before 2015 to learn from
    scored = out["if_fit_end"].notna()
    assert scored.any()
    assert (pd.to_datetime(frame.loc[scored, "date"]) >= out.loc[scored, "if_fit_end"]).all()
    assert (out.loc[scored, "if_fit_end"].dt.year == years[scored]).all()
