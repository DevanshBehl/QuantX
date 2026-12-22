"""Decision engine truth table (plan §14.3, §21.2), expected return, risk levels and sizing."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from app.core.config import CostsConfig, RiskConfig
from app.decision.batch import data_ok, decide_all, make_inputs
from app.decision.engine import REASONS, Inputs, Thresholds, decide, decision_counts
from app.decision.expected_return import (
    ClassReturns,
    estimate_class_returns,
    expected_return,
    vol_scale,
)
from app.risk.levels import position_size_pct, trade_levels

T = Thresholds(
    theta_buy=0.50,
    theta_sell=0.50,
    delta=0.15,
    rho_min=0.003,
    sas_veto=65,
    sas_caution=40,
    min_rr=1.5,
)
COSTS = CostsConfig(commission_bps=10, slippage_bps=5, crypto_slippage_bps=10)
RISK = RiskConfig(
    k_sl=2.0,
    k_tp=3.0,
    risk_per_trade=0.01,
    max_position_pct=0.20,
    max_gross_exposure=1.0,
    max_positions=5,
)
MU = ClassReturns((-1.3, 0.0, 1.3), 1000, "test")


def inputs(**changes: object) -> Inputs:
    """A clean BUY case: P(UP) 0.60, low risk, σ·√h = 5%, ATR 2% of a 100 close."""
    base = Inputs(
        symbol="AAA",
        as_of=pd.Timestamp("2024-01-02"),
        probabilities=(0.15, 0.25, 0.60),
        prediction_status="OK",
        abstain_reasons=(),
        model_reliable=True,
        data_ok=True,
        sas=10.0,
        sas_category="LOW",
        rsi=55.0,
        close=100.0,
        atr=2.0,
        vol_scale=0.05,
    )
    return replace(base, **changes)  # type: ignore[arg-type]


def run(**changes: object):  # type: ignore[no-untyped-def]
    return decide(inputs(**changes), MU, T, COSTS, RISK)


# ---------------------------------------------------------------- truth table


def test_buy() -> None:
    s = run()
    assert s.decision == "BUY" and s.reasons == ["BUY_EDGE"]
    # E[r] = 0.05 · (0.15·−1.3 + 0.60·1.3) = 0.02925; net = − 2·(10+5) bps
    assert s.expected_return_gross == pytest.approx(0.02925)
    assert s.expected_return_net == pytest.approx(0.02925 - 0.003)
    assert (s.stop_loss, s.take_profit) == pytest.approx((96.0, 106.0))
    assert s.risk_reward == pytest.approx(1.5)
    assert s.position_size_pct == pytest.approx(0.20)  # 1% risk / 4% stop = 25%, capped at 20%
    assert s.explanation.startswith("BUY:")


def test_sell() -> None:
    s = run(probabilities=(0.60, 0.25, 0.15))
    assert s.decision == "SELL" and s.reasons == ["SELL_EDGE"]
    assert s.expected_return_net == pytest.approx(0.02925 - 0.003)  # net of a short
    assert s.stop_loss == pytest.approx(104.0) and s.take_profit == pytest.approx(94.0)
    assert s.position_size_pct == 0  # SELL exits; it does not size a new position


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"data_ok": False}, "DATA_QUALITY"),
        ({"model_reliable": False}, "MODEL_UNRELIABLE"),
        ({"sas": 65.0, "sas_category": "HIGH"}, "MANIPULATION_RISK"),
        ({"sas": 92.0, "sas_category": "CRITICAL"}, "MANIPULATION_RISK"),
        (
            {"prediction_status": "ABSTAIN", "abstain_reasons": ("LOW_MARGIN",)},
            "UNCERTAIN_PREDICTION",
        ),
    ],
)
def test_no_trade_gates(changes: dict[str, object], reason: str) -> None:
    s = run(**changes)
    assert s.decision == "NO_TRADE"
    assert s.reasons[0] == reason
    assert s.position_size_pct == 0


def test_gates_are_checked_in_order() -> None:
    s = run(data_ok=False, model_reliable=False, sas=90.0, prediction_status="ABSTAIN")
    assert s.reasons == ["DATA_QUALITY", "MODEL_UNRELIABLE"]
    s = run(sas=90.0, sas_category="CRITICAL", prediction_status="ABSTAIN")
    assert s.reasons == ["MANIPULATION_RISK"]  # manipulation before uncertainty


def test_moderate_risk_halves_size() -> None:
    s = run(sas=50.0, sas_category="MODERATE")
    assert s.decision == "BUY" and "MANIPULATION_CAUTION" in s.reasons
    assert s.position_size_pct == pytest.approx(0.5 * 0.20)
    assert "halved" in s.explanation


@pytest.mark.parametrize(
    ("changes", "reasons"),
    [
        ({"probabilities": (0.20, 0.35, 0.45)}, ["PROBABILITY_BELOW_THRESHOLD"]),
        ({"probabilities": (0.42, 0.03, 0.55)}, ["MARGIN_TOO_SMALL"]),
        ({"vol_scale": 0.005}, ["EXPECTED_RETURN_TOO_LOW"]),
        (
            {"probabilities": (0.33, 0.34, 0.33)},
            ["PROBABILITY_BELOW_THRESHOLD", "MARGIN_TOO_SMALL", "EXPECTED_RETURN_TOO_LOW"],
        ),
    ],
)
def test_hold_names_failed_checks(changes: dict[str, object], reasons: list[str]) -> None:
    s = run(**changes)
    assert s.decision == "HOLD"
    assert s.reasons == reasons
    assert "No trade is forced" in s.explanation


def test_risk_reward_floor() -> None:
    risk = RISK.model_copy(update={"k_tp": 2.0})  # R:R = 1.0
    s = decide(inputs(), MU, T, COSTS, risk)
    assert s.decision == "HOLD" and s.reasons == ["RISK_REWARD_TOO_LOW"]


def test_rsi_guards() -> None:
    assert run(rsi=85.0).reasons == ["RSI_OVERBOUGHT"]
    assert run(rsi=80.0).decision == "BUY"  # the guard is strictly above 80
    s = run(probabilities=(0.60, 0.25, 0.15), rsi=15.0)
    assert s.decision == "HOLD" and s.reasons == ["RSI_OVERSOLD"]


def test_missing_volatility_holds() -> None:
    s = run(atr=None)
    assert s.decision == "HOLD" and s.reasons == ["NO_VOLATILITY"]
    assert s.expected_return_gross is None and s.stop_loss is None


def test_exact_thresholds_pass() -> None:
    # P(UP) exactly θ and margin exactly δ: both are "≥" rules
    s = run(probabilities=(0.35, 0.15, 0.50))
    assert s.decision == "BUY"


def test_crypto_costs_more() -> None:
    eq, cr = run(), run(asset_type="crypto")
    assert eq.costs_used["round_trip"] == pytest.approx(0.003)
    assert cr.costs_used["round_trip"] == pytest.approx(0.004)
    assert cr.expected_return_net == pytest.approx(eq.expected_return_net - 0.001)


def test_every_reason_is_documented() -> None:
    cases = [
        run(),
        run(probabilities=(0.6, 0.25, 0.15)),
        run(data_ok=False),
        run(rsi=90.0),
        run(sas=50.0, sas_category="MODERATE"),
        run(probabilities=(0.33, 0.34, 0.33)),
    ]
    for s in cases:
        assert set(s.reasons) <= set(REASONS)
        assert s.thresholds_used["theta_buy"] == 0.50
        assert abs(sum(s.probabilities.values()) - 1) < 1e-9


def test_decisions_on_random_inputs_are_valid() -> None:
    rng = np.random.default_rng(0)
    out = []
    for p in rng.dirichlet([1, 1, 1], size=500):
        s = run(
            probabilities=tuple(p), sas=float(rng.uniform(0, 100)), rsi=float(rng.uniform(0, 100))
        )
        out.append(s)
        if s.decision == "BUY":
            assert p[2] >= 0.5 and p[2] - p[0] >= 0.15 and s.manipulation_risk["score"] < 65
            assert 0 < s.position_size_pct <= 0.20
        if s.manipulation_risk["score"] >= 65:
            assert s.decision == "NO_TRADE"
    counts = decision_counts(out)
    assert sum(counts.values()) == 500 and set(counts) == {"BUY", "SELL", "HOLD", "NO_TRADE"}


# ---------------------------------------------------------------- expected return & risk


def test_class_returns_by_hand() -> None:
    rows = pd.DataFrame(
        {
            "label": [0.0, 0.0, 1.0, 2.0, np.nan],
            "fwd_ret": [-0.02, -0.04, 0.0, 0.03, 0.5],
            "tau": [0.01, 0.01, 0.01, 0.01, 0.01],
        }
    )
    mu = estimate_class_returns(rows, k=0.5, name="x")  # σ·√h = τ / k = 0.02
    assert mu.mu == pytest.approx((-1.5, 0.0, 1.5))
    assert mu.rows == 4
    assert ClassReturns.from_dict(mu.to_dict()) == mu
    np.testing.assert_allclose(vol_scale([0.01], 0.5), [0.02])
    np.testing.assert_allclose(expected_return([[0.2, 0.3, 0.5]], mu, 0.02), [0.02 * 0.45])
    with pytest.raises(ValueError, match="UP"):
        estimate_class_returns(rows.loc[rows["label"] != 2], 0.5, "x")


def test_levels_and_sizing() -> None:
    lv = trade_levels(50.0, 1.0, 2.0, 3.0)
    assert (lv.stop_loss, lv.take_profit, lv.risk_reward) == pytest.approx((48.0, 53.0, 1.5))
    assert position_size_pct(lv, 0.01, 0.20) == pytest.approx(0.20)  # 4% stop → 25%, capped
    wide = trade_levels(50.0, 5.0, 2.0, 3.0)  # 20% stop → 5% position
    assert position_size_pct(wide, 0.01, 0.20) == pytest.approx(0.05)
    assert position_size_pct(wide, 0.01, 0.20, scale=0.5) == pytest.approx(0.025)
    with pytest.raises(ValueError):
        trade_levels(50.0, 0.0, 2.0, 3.0)


def test_batch_inputs_from_dataset_rows() -> None:
    rows = pd.DataFrame(
        {
            "symbol": ["A", "B"],
            "date": pd.to_datetime(["2020-01-02", "2020-01-02"]),
            "asset_type": ["equity", "crypto"],
            "close": [100.0, 10.0],
            "quality_flags": [0, 1],
            "has_features": [True, True],
            "rsi_14": [0.55, 0.5],
            "atr_pct_14": [0.02, 0.05],
            "tau": [0.025, 0.05],
        }
    )
    probs = np.array([[0.15, 0.25, 0.60], [0.15, 0.25, 0.60]])
    sas = pd.DataFrame({"sas": [10.0, np.nan], "category": ["LOW", None]})
    xs = make_inputs(rows, probs, ["OK", "OK"], [[], []], True, 0.5, sas)
    assert xs[0].atr == pytest.approx(2.0) and xs[0].rsi == pytest.approx(55)
    assert xs[0].vol_scale == pytest.approx(0.05)
    assert xs[1].data_ok is False and xs[1].sas is None  # zero-volume flag
    out = decide_all(xs, MU, T, COSTS, RISK)
    assert [s.decision for s in out] == ["BUY", "NO_TRADE"]
    assert data_ok(np.array([0, 1, 2, 4])).tolist() == [True, False, True, False]
