"""The Suspicious Activity Score: combination, tail mapping, categories, episodes, alerts, and
the fitted detector on injected and quiet series (plan §21.2)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.core.config import DEFAULT_CONFIG_PATH, AppConfig, load_config
from app.manipulation.explain import LIMITATIONS, explain, make_alert
from app.manipulation.rules import PUMP_AND_DUMP
from app.manipulation.scoring import (
    CATEGORIES,
    Detector,
    categorize,
    combine,
    episodes,
    tail,
)
from app.manipulation.synthetic import PumpDump, inject
from tests.helpers import make_bars


def test_tail_mapping() -> None:
    np.testing.assert_allclose(
        tail(np.array([0.0, 0.5, 0.9, 0.99, 0.999, 1.0, np.nan])),
        [0.0, np.log10(2) / 3, 1 / 3, 2 / 3, 1.0, 1.0, np.nan],
    )


def test_combine() -> None:
    w = (0.35, 0.35, 0.30)
    s = combine(
        pd.Series([1.0, 0.0, 0.5]), pd.Series([1.0, 0.0, 0.5]), pd.Series([1.0, 0.0, 0.5]), w
    )
    np.testing.assert_allclose(s, [100, 0, 50])
    # S_if missing: z and rules share its weight (0.5 / 0.5)
    s = combine(pd.Series([1.0]), pd.Series([0.0]), pd.Series([np.nan]), w)
    assert s.iloc[0] == pytest.approx(50)
    # no Layer 1 baseline → no score
    assert np.isnan(combine(pd.Series([np.nan]), pd.Series([1.0]), pd.Series([1.0]), w).iloc[0])


def test_categories_boundaries() -> None:
    cats = categorize(pd.Series([0, 39.9, 40, 64.99, 65, 84.9, 85, 100, np.nan]), [40, 65, 85])
    assert cats.tolist() == [
        "LOW",
        "LOW",
        "MODERATE",
        "MODERATE",
        "HIGH",
        "HIGH",
        "CRITICAL",
        "CRITICAL",
        None,
    ]
    assert set(CATEGORIES) == {"LOW", "MODERATE", "HIGH", "CRITICAL"}


def test_episodes_merge_nearby_days() -> None:
    dates = pd.bdate_range("2024-01-01", periods=30)
    score = np.zeros(30)
    score[[3, 4, 7]] = 70  # gap of 3 bars → one episode
    score[[20]] = 90  # far away → a second one
    table = pd.DataFrame({"symbol": "A", "date": dates, "sas": score})
    eps = episodes(table, 65)
    assert len(eps) == 2
    assert eps.iloc[0]["days"] == 3 and eps.iloc[0]["start"] == dates[3]
    assert eps.iloc[1]["peak"] == 90
    assert len(episodes(table, 65, merge_gap=1)) == 3
    assert episodes(table, 95).empty


# ---------------------------------------------------------------- fitted detector


@pytest.fixture(scope="module")
def cfg() -> AppConfig:
    return load_config(DEFAULT_CONFIG_PATH)


def quiet(n: int, seed: int, start: str = "2014-01-01") -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    b = make_bars(n, start=start, seed=seed)
    b["volume"] = 50_000 * np.exp(rng.normal(0, 0.2, n))
    return b


@pytest.fixture(scope="module")
def detector(cfg: AppConfig) -> Detector:
    bars = {f"A{i}": quiet(1_800, i) for i in range(4)}
    return Detector.fit(bars, cfg)


def test_injected_pump_scores_high_with_pattern(detector: Detector) -> None:
    b = quiet(1_800, 9)
    event = PumpDump(run_up=1.5, pump_days=3, volume_mult=12, retrace=0.9, dump_days=4)
    out = detector.score(inject(b, 1_500, event))
    window = out.iloc[1_500:1_510]
    assert window["sas"].max() >= 65
    assert (window["pattern_label"] == PUMP_AND_DUMP).any()
    assert out["sas"].dropna().between(0, 100).all()


def test_quiet_series_scores_low(detector: Detector) -> None:
    out = detector.score(quiet(1_800, 11))
    assert (out["sas"].dropna().iloc[200:] < 65).mean() > 0.995
    assert out["sas"].dropna().median() < 40


def test_pattern_alert_is_not_before_the_reversal(detector: Detector) -> None:
    b = quiet(1_800, 9)
    event = PumpDump(run_up=1.0, pump_days=3, volume_mult=10, retrace=0.8, dump_days=4)
    out = detector.score(inject(b, 1_500, event))
    first = out.index[out["pattern_label"] == PUMP_AND_DUMP].min()
    peak = 1_500 + event.pump_days - 1
    assert first > peak


def test_forests_only_use_earlier_years(detector: Detector) -> None:
    for year, layer in detector.forests.items():
        assert layer.train_end == pd.Timestamp(year=year, month=1, day=1)
        assert layer.train_start >= layer.train_end - pd.DateOffset(years=3)


def test_alert_payload_and_explanation(detector: Detector) -> None:
    b = quiet(1_800, 9)
    out = detector.score(inject(b, 1_500, PumpDump(1.5, 3, 12, 0.9, 4)))
    day = out.loc[1_500:1_510, "sas"].idxmax()
    alert = make_alert("SYN_TEST_0", out.loc[day], label_source="synthetic")
    assert alert["label_source"] == "synthetic"
    assert alert["category"] in ("HIGH", "CRITICAL")
    assert 0 <= alert["score"] <= 100
    assert alert["limitations"] == LIMITATIONS
    for rule in alert["indicators"]["rules_fired"]:
        assert rule in alert["explanation"]  # every fired rule is named
    text = explain("SYN_TEST_0", out.loc[day])
    assert "not evidence of manipulation" in text and "SYN_TEST_0" in text
