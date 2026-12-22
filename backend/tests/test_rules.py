"""Detector Layer 2: each rule on a constructed case, pattern labels, causality, S_r."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.manipulation.rules import (
    PUMP_AND_DUMP,
    PUMP_PHASE,
    RULE_WEIGHTS,
    RULES,
    rules,
    rules_fired,
)
from app.manipulation.synthetic import PumpDump, inject
from tests.helpers import make_bars


def quiet_bars(n: int = 200, seed: int = 0) -> pd.DataFrame:
    """Calm random walk (σ ≈ 1%/day) with steady volume: no rule should fire."""
    rng = np.random.default_rng(seed)
    b = make_bars(n, seed=seed)
    b["volume"] = 50_000 * np.exp(rng.normal(0, 0.1, n))
    return b


def test_quiet_series_fires_nothing() -> None:
    out = rules(quiet_bars())
    assert not out[list(RULES)].any().any()
    assert out["pattern"].isna().all()
    assert (out["s_r"] == 0).all()


def test_weights_sum_to_one() -> None:
    assert sum(RULE_WEIGHTS.values()) == pytest.approx(1.0)


def test_r1_needs_both_15_percent_and_three_sigma() -> None:
    b = quiet_bars()
    b.loc[150:, ["open", "high", "low", "close"]] *= 1.20  # +20% gap on one day
    out = rules(b)
    assert out.at[150, "R1"]
    assert not out.loc[:149, "R1"].any()
    small = quiet_bars()
    small.loc[150:, ["open", "high", "low", "close"]] *= 1.10  # 10%: below the 15% floor
    assert not rules(small).at[150, "R1"]


def test_r2_volume_spike_against_previous_median() -> None:
    b = quiet_bars()
    b.loc[150, "volume"] = b.loc[90:149, "volume"].median() * 3.5
    out = rules(b)
    assert out.at[150, "R2"] and out.at[150, "vol_ratio"] == pytest.approx(3.5)
    assert not out.at[151, "R2"]


def test_r3_volatility_expansion() -> None:
    b = quiet_bars(260)
    rng = np.random.default_rng(5)
    wild = np.exp(np.cumsum(rng.normal(0, 0.06, 10)))  # 6% daily moves for 10 days
    b.loc[200:209, ["open", "high", "low", "close"]] = b.loc[
        200:209, ["open", "high", "low", "close"]
    ].mul(wild, axis=0)
    b.loc[210:, ["open", "high", "low", "close"]] *= wild[-1]
    assert rules(b).loc[205:209, "R3"].any()


def test_r4_reversal_and_pattern_on_the_reversal_bar() -> None:
    b = quiet_bars()
    event = PumpDump(run_up=0.8, pump_days=3, volume_mult=8, retrace=0.9, dump_days=3)
    out = rules(inject(b, 150, event))
    peak = 152
    assert out.loc[150:peak, "R1"].any() and out.loc[150:peak, "R2"].any()
    first = out.index[out["pattern"] == PUMP_AND_DUMP].min()
    assert first > peak  # only once the reversal has happened
    assert out.at[first, "R4"]
    assert out.at[first, "reversal_pct"] >= 0.5
    assert out.at[first, "run_up_pct"] == pytest.approx(0.8, rel=0.15)
    assert out.loc[:149, "R4"].sum() == 0


def test_reversal_without_volume_is_not_a_pump_and_dump() -> None:
    b = quiet_bars()
    event = PumpDump(run_up=0.8, pump_days=3, volume_mult=1.0, retrace=0.9, dump_days=3)
    out = rules(inject(b, 150, event))
    assert out["R4"].any()
    assert (out["pattern"] != PUMP_AND_DUMP).all()


def test_pump_phase_needs_r1_r2_r3_together() -> None:
    b = quiet_bars(260)
    event = PumpDump(run_up=2.0, pump_days=4, volume_mult=10, retrace=0.6, dump_days=5)
    out = rules(inject(b, 200, event))
    phase = out["pattern"] == PUMP_PHASE
    assert phase.any()
    assert (out.loc[phase, ["R1", "R2", "R3"]]).all().all()


def test_r5_heavy_volume_without_price_move() -> None:
    b = quiet_bars()
    b.loc[150, "volume"] *= 5
    b.loc[150, "close"] = b.loc[149, "close"] * 1.0005
    b.loc[150, "high"] = max(b.loc[150, "high"], b.loc[150, "close"])
    b.loc[150, "low"] = min(b.loc[150, "low"], b.loc[150, "close"])
    assert rules(b).at[150, "R5"]


def test_r6_needs_three_of_five_days() -> None:
    b = quiet_bars()
    base = b.loc[90:149, "volume"].median()
    b.loc[[150, 152], "volume"] = base * 4
    out = rules(b)
    assert not out.loc[150:154, "R6"].any()  # only two high-volume days
    b.loc[154, "volume"] = base * 4
    out = rules(b)
    assert out.at[154, "R6"] and not out.at[153, "R6"]


def test_s_r_is_the_weighted_share() -> None:
    b = quiet_bars()
    b.loc[150, "volume"] *= 5
    out = rules(b)
    row = out.loc[150]
    assert row["s_r"] == pytest.approx(sum(RULE_WEIGHTS[r] for r in rules_fired(row)))
    assert out["s_r"].between(0, 1).all()


@settings(max_examples=15, deadline=None)
@given(cut=st.integers(min_value=1, max_value=199))
def test_no_look_ahead(cut: int) -> None:
    b = inject(quiet_bars(), 150, PumpDump(1.0, 3, 8, 0.9, 4))
    full = rules(b)
    part = rules(b.iloc[:cut])
    pd.testing.assert_frame_equal(part, full.iloc[:cut], check_dtype=False)


def test_scale_invariance() -> None:
    b = inject(quiet_bars(), 150, PumpDump(1.0, 3, 8, 0.9, 4))
    scaled = b.copy()
    scaled[["open", "high", "low", "close"]] *= 37
    scaled["volume"] *= 1_000
    a, s = rules(b), rules(scaled)
    assert a[list(RULES)].equals(s[list(RULES)])
    assert a["pattern"].equals(s["pattern"])
