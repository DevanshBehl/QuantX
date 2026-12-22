"""Calibration (sigmoid / isotonic / none), the reliability rule, abstention and coverage."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import pytest
from sklearn.base import BaseEstimator, ClassifierMixin

from app.core.config import AbstentionConfig
from app.prediction.calibration.abstention import (
    REASONS,
    Context,
    abstain,
    coverage_curve,
    feature_ranges,
    history_counts,
    normalized_entropy,
    out_of_range,
)
from app.prediction.calibration.calibrate import (
    calibrate,
    curves_within_bands,
    fit_calibrator,
    reliability_curves,
    reliability_verdict,
)
from app.prediction.models import Climatology, make_logreg

FEATURES = ("f0", "f1")


def make_rows(n: int = 3_000, seed: int = 0, start: str = "2021-01-01") -> pd.DataFrame:
    """A learnable 3-class problem laid out like dataset rows (date, label_end, features)."""
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, 2))
    score = 1.5 * x[:, 0] + rng.normal(size=n)
    label = np.digitize(score, [-0.6, 0.6]).astype(float)
    dates = pd.Series(pd.date_range(start, periods=n, freq="D"))
    return pd.DataFrame(
        {
            "date": dates,
            "label_end": dates + pd.Timedelta(days=5),
            "f0": x[:, 0],
            "f1": x[:, 1],
            "label": label,
            "symbol": "AAA",
        }
    )


class Overconfident(ClassifierMixin, BaseEstimator):
    """Wraps a fitted model and sharpens its probabilities (p^3, renormalized)."""

    def __init__(self, model: Any = None) -> None:
        self.model = model

    def fit(self, x: np.ndarray, y: np.ndarray) -> Overconfident:
        self.classes_ = np.arange(3)
        return self

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        p = self.model.predict_proba(x) ** 3
        out: np.ndarray = p / p.sum(axis=1, keepdims=True)
        return out

    def predict(self, x: np.ndarray) -> np.ndarray:
        return np.asarray(self.predict_proba(x).argmax(axis=1))


def sharp(model: Any) -> Overconfident:
    return Overconfident(model).fit(np.zeros((1, 2)), np.zeros(1))


@pytest.fixture(scope="module")
def train_model() -> object:
    train = make_rows(4_000, seed=1, start="2015-01-01")
    return make_logreg().fit(train[list(FEATURES)].to_numpy(), train["label"].astype(int))


@pytest.fixture(scope="module")
def clim() -> Climatology:
    train = make_rows(4_000, seed=1, start="2015-01-01")
    return Climatology().fit(train[list(FEATURES)].to_numpy(), train["label"].astype(int))


def test_calibrated_probabilities_sum_to_one(train_model: object) -> None:
    rows = make_rows()
    x, y = rows[list(FEATURES)].to_numpy(), rows["label"].astype(int).to_numpy()
    for method in ("sigmoid", "isotonic"):
        p = fit_calibrator(sharp(train_model), x, y, method).predict_proba(x)
        np.testing.assert_allclose(p.sum(axis=1), 1.0, atol=1e-9)
        assert ((p >= 0) & (p <= 1)).all()
    assert fit_calibrator(train_model, x, y, "none") is train_model
    with pytest.raises(ValueError, match="unknown"):
        fit_calibrator(train_model, x, y, "banana")


def test_isotonic_is_monotone_per_class(train_model: object) -> None:
    rows = make_rows()
    x, y = rows[list(FEATURES)].to_numpy(), rows["label"].astype(int).to_numpy()
    cal = fit_calibrator(sharp(train_model), x, y, "isotonic")
    for k in range(3):
        iso = cal.calibrated_classifiers_[0].calibrators[k]
        grid = np.linspace(0, 1, 200)
        assert (np.diff(iso.predict(grid)) >= -1e-12).all()


def test_calibration_repairs_an_overconfident_model(train_model: object, clim: Climatology) -> None:
    result = calibrate(sharp(train_model), clim, make_rows(), FEATURES, "toy", seed=0)
    assert set(result.holdout) == {"none", "sigmoid", "isotonic"}
    assert result.chosen in ("sigmoid", "isotonic")
    assert result.holdout[result.chosen]["log_loss"] < result.holdout["none"]["log_loss"]
    assert result.holdout[result.chosen]["ece"] < result.holdout["none"]["ece"]


def test_calibrator_never_sees_its_holdout_or_training_rows(
    train_model: object, clim: Climatology
) -> None:
    calib = make_rows()
    result = calibrate(train_model, clim, calib, FEATURES, "toy")
    fit_end = pd.Timestamp(result.rows["fit"]["end"])
    hold_start = pd.Timestamp(result.rows["holdout"]["start"])
    assert fit_end < hold_start
    assert result.rows["fit"]["rows"] + result.rows["holdout"]["rows"] < len(calib)  # purge
    assert result.rows["holdout"]["rows"] == pytest.approx(0.25 * len(calib), rel=0.05)


def test_well_calibrated_model_keeps_none_or_passes(train_model: object, clim: Climatology) -> None:
    result = calibrate(train_model, clim, make_rows(seed=3), FEATURES, "toy")
    assert result.verdict["beats_climatology"]
    assert result.holdout[result.chosen]["ece"] < 0.05


def test_reliability_curves_and_bands() -> None:
    rng = np.random.default_rng(0)
    p = rng.dirichlet([2, 2, 2], size=20_000)
    y = np.array([rng.choice(3, p=row) for row in p])
    curves = reliability_curves(y, p)
    assert set(curves) == {"down", "sideways", "up"}
    assert curves_within_bands(y, p)["ok"]  # calibrated by construction
    sharp = p**3 / (p**3).sum(axis=1, keepdims=True)
    bad = curves_within_bands(y, sharp)
    assert not bad["ok"] and bad["misses"]


def test_reliability_verdict() -> None:
    good = {"ece": 0.03, "log_loss": 1.0}
    assert reliability_verdict(good, 1.05, {"ok": True})["reliable"]
    assert not reliability_verdict({"ece": 0.06, "log_loss": 1.0}, 1.05, {"ok": True})["reliable"]
    assert not reliability_verdict(good, 0.99, {"ok": True})["reliable"]
    assert not reliability_verdict(good, 1.05, {"ok": False})["reliable"]


# ---------------------------------------------------------------- abstention

CFG = AbstentionConfig(min_max_prob=0.45, min_margin=0.10, max_entropy=0.95, min_history=252)


def test_entropy() -> None:
    np.testing.assert_allclose(normalized_entropy([[1 / 3] * 3, [1, 0, 0]]), [1.0, 0.0], atol=1e-9)


def test_probability_checks() -> None:
    p = np.array(
        [
            [0.10, 0.20, 0.70],  # confident: OK
            [0.32, 0.32, 0.36],  # low confidence, low margin, high entropy
            [0.05, 0.47, 0.48],  # confident enough but no margin
        ]
    )
    status, reasons = abstain(p, CFG)
    assert status.tolist() == ["OK", "ABSTAIN", "ABSTAIN"]
    assert reasons[0] == []
    assert set(reasons[1]) == {"LOW_CONFIDENCE", "LOW_MARGIN", "HIGH_ENTROPY"}
    assert reasons[2] == ["LOW_MARGIN"]


def test_context_checks() -> None:
    p = np.tile([0.1, 0.2, 0.7], (4, 1))
    ctx = Context(
        history=np.array([300, 100, 300, 300]),
        data_ok=np.array([True, True, False, True]),
        feature_in_range=np.array([True, True, True, False]),
    )
    _, reasons = abstain(p, CFG, ctx)
    assert reasons == [[], ["INSUFFICIENT_HISTORY"], ["DATA_QUALITY"], ["FEATURE_OUT_OF_RANGE"]]
    status, reasons = abstain(p, CFG, Context(model_reliable=False))
    assert (status == "ABSTAIN").all() and all(r == ["MODEL_UNRELIABLE"] for r in reasons)
    assert set(REASONS) >= {r for rs in reasons for r in rs}


def test_feature_ranges() -> None:
    train = pd.DataFrame({"a": np.arange(10_000.0), "b": np.zeros(10_000)})
    ranges = feature_ranges(train, ("a", "b"))
    assert ranges["a"][0] == pytest.approx(9.999) and ranges["a"][1] == pytest.approx(9989.001)
    new = pd.DataFrame({"a": [5_000.0, -1.0, 5_000.0, np.nan], "b": [0.0, 0.0, 1.0, 0.0]})
    assert out_of_range(new, ranges).tolist() == [False, True, True, True]


def test_coverage_curve() -> None:
    y = np.array([2, 2, 0, 1])
    p = np.array([[0.1, 0.1, 0.8], [0.3, 0.3, 0.4], [0.5, 0.3, 0.2], [0.4, 0.35, 0.25]])
    rows = {r["threshold"]: r for r in coverage_curve(y, p, [0.0, 0.45, 0.9])}
    assert rows[0.0]["coverage"] == 1 and rows[0.0]["accuracy"] == 0.75
    assert rows[0.45]["rows"] == 2 and rows[0.45]["accuracy"] == 1.0
    assert rows[0.9]["rows"] == 0 and np.isnan(rows[0.9]["accuracy"])


def test_history_counts() -> None:
    frame = pd.DataFrame(
        {
            "symbol": ["A", "B", "A", "A", "B"],
            "date": pd.to_datetime(
                ["2020-01-01", "2020-01-01", "2020-01-02", "2020-01-03", "2020-01-02"]
            ),
        }
    )
    assert history_counts(frame).tolist() == [0, 0, 1, 2, 1]
