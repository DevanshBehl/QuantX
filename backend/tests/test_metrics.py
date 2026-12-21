"""Probability metrics against hand-computed values and known limits."""

from __future__ import annotations

import numpy as np
import pytest

from app.prediction.calibration import metrics as m

Y = np.array([2, 0, 1, 2])
P = np.array(
    [
        [0.1, 0.2, 0.7],
        [0.6, 0.3, 0.1],
        [0.2, 0.5, 0.3],
        [0.3, 0.3, 0.4],
    ]
)


def test_log_loss_by_hand() -> None:
    expected = -(np.log(0.7) + np.log(0.6) + np.log(0.5) + np.log(0.4)) / 4
    assert m.log_loss(Y, P) == pytest.approx(expected)


def test_brier_by_hand() -> None:
    rows = [
        0.1**2 + 0.2**2 + 0.3**2,
        0.4**2 + 0.3**2 + 0.1**2,
        0.2**2 + 0.5**2 + 0.3**2,
        0.3**2 + 0.3**2 + 0.6**2,
    ]
    assert m.brier_score(Y, P) == pytest.approx(np.mean(rows))


def test_ece_by_hand() -> None:
    # top-label confidences 0.7, 0.6, 0.5, 0.4; all four predictions are correct.
    # 15 bins of width 1/15: each confidence is alone in its bin → gaps 0.3, 0.4, 0.5, 0.6
    assert m.ece(Y, P) == pytest.approx((0.3 + 0.4 + 0.5 + 0.6) / 4)
    # 2 bins: [0, .5) holds 0.4 (gap .6); [.5, 1] holds .7 .6 .5 (mean conf .6, acc 1 → gap .4)
    assert m.ece(Y, P, n_bins=2) == pytest.approx((1 * 0.6 + 3 * 0.4) / 4)


def test_perfect_and_uniform_forecasts() -> None:
    y = np.array([0, 1, 2, 2])
    perfect = m.one_hot(y)
    assert m.log_loss(y, perfect) == pytest.approx(0, abs=1e-12)
    assert m.brier_score(y, perfect) == 0
    assert m.ece(y, perfect) == 0
    uniform = np.full((4, 3), 1 / 3)
    assert m.log_loss(y, uniform) == pytest.approx(np.log(3))
    assert m.brier_score(y, uniform) == pytest.approx(2 / 3)


def test_calibrated_forecasts_have_small_ece() -> None:
    """Outcomes drawn from the forecast probabilities themselves → ECE ≈ 0."""
    rng = np.random.default_rng(0)
    p = rng.dirichlet([2, 2, 2], size=50_000)
    y = np.array([rng.choice(3, p=row) for row in p])
    assert m.ece(y, p) < 0.01
    assert m.classwise_ece(y, p) < 0.01
    overconfident = p**3 / (p**3).sum(axis=1, keepdims=True)
    assert m.ece(y, overconfident) > 0.05


def test_skill() -> None:
    assert m.skill(0.9, 1.0) == pytest.approx(0.1)
    assert m.skill(1.0, 1.0) == 0
    assert m.skill(1.2, 1.0) < 0
    assert np.isnan(m.skill(1.0, 0.0))


def test_evaluate_contents() -> None:
    ref = np.tile([0.25, 0.25, 0.5], (4, 1))
    out = m.evaluate(Y, P, reference=ref)
    assert out["n"] == 4
    assert out["accuracy"] == 1.0
    assert out["confusion_matrix"] == [[1, 0, 0], [0, 1, 0], [0, 0, 2]]
    assert out["class_freq"] == [0.25, 0.25, 0.5]
    assert out["log_loss_skill"] == pytest.approx(1 - m.log_loss(Y, P) / m.log_loss(Y, ref))
    assert out["brier_skill"] == pytest.approx(1 - m.brier_score(Y, P) / m.brier_score(Y, ref))
    assert out["roc_auc_ovr"] == pytest.approx(1.0)


def test_auc_is_nan_when_a_class_is_missing() -> None:
    assert np.isnan(m.evaluate(np.array([0, 2]), P[:2])["roc_auc_ovr"])


def test_extreme_probabilities_stay_finite() -> None:
    assert np.isfinite(m.log_loss([0], [[0.0, 0.0, 1.0]]))


@pytest.mark.parametrize(
    ("y", "p", "match"),
    [
        ([0], [[0.5, 0.5]], "shape"),
        ([0, 1], [[0.2, 0.3, 0.5]], "same"),
        ([3], [[0.2, 0.3, 0.5]], "labels"),
        ([0], [[0.2, 0.3, 0.6]], "sum to 1"),
        ([0], [[-0.1, 0.6, 0.5]], "non-negative"),
        ([0], [[np.nan, 0.5, 0.5]], "finite"),
    ],
)
def test_bad_input(y: list[int], p: list[list[float]], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        m.log_loss(y, p)
