"""Probability calibration: make "60% UP" mean UP about 60% of the time (plan §13.1).

A model's raw probabilities can be systematically too confident, or not confident enough. A
calibrator is a small second model that maps raw probabilities to corrected ones. It is fitted
on data the model never saw: the **calibration split** (2021 – mid 2022).

* `none`: no correction. Suits models that are already well calibrated.
* `sigmoid` (Platt, 1999): a logistic curve per class (one-vs-rest), then each row is
  renormalized to sum to 1. Suits small data and S-shaped distortions.
* `isotonic` (Zadrozny & Elkan, 2002): a free-form increasing step function per class, then
  renormalized. Needs a lot of data (≳ 1,000 rows per class); can overfit when small.

**Fitting and choosing.** The calibration split is divided by date: calibrators are fitted on
its first 75%, and the three methods are compared on its last 25%, with purge and embargo in
between. The winner has the lowest log loss on that held-out quarter; ties (within 0.0001) go
to the lower ECE. The fitted model itself is frozen (scikit-learn's `FrozenEstimator`): only
the calibrator learns.

**Reliability rule** (plan §13.2). Probabilities are called *reliable* only if, on held-out
rows: ECE ≤ 0.05, log loss < climatology's, and each class's reliability curve stays inside
its bootstrap 95% band. In Week 7 this is checked on the held-out calibration quarter (a
provisional verdict); the final evaluation (Week 13) checks it again on the locked test split.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV, calibration_curve
from sklearn.frozen import FrozenEstimator

from app.core.constants import CLASSES
from app.features.splits import holdout_tail
from app.prediction.calibration.metrics import N_CLASSES, evaluate
from app.prediction.training import xy

METHODS: Final = ("none", "sigmoid", "isotonic")
HOLDOUT_FRACTION: Final = 0.25
TIE: Final = 1e-4
MAX_ECE: Final = 0.05
CURVE_BINS: Final = 10
MIN_BIN_ROWS: Final = 30  # bins with fewer rows are too noisy to judge
N_BOOT: Final = 200


def fit_calibrator(model: Any, x: np.ndarray, y: np.ndarray, method: str) -> Any:
    """`model` unchanged for 'none'; otherwise a calibrator on top of the frozen model."""
    if method == "none":
        return model
    if method not in METHODS:
        raise ValueError(f"unknown calibration method {method!r}; expected one of {METHODS}")
    return CalibratedClassifierCV(FrozenEstimator(model), method=method).fit(x, y)


def reliability_curves(
    y: npt.ArrayLike, p: npt.ArrayLike, n_bins: int = CURVE_BINS
) -> dict[str, dict[str, list[float]]]:
    """Per class: mean predicted probability and observed frequency in equal-width bins."""
    y_arr, p_arr = np.asarray(y), np.asarray(p, dtype="float64")
    out = {}
    for k, name in enumerate(CLASSES):
        prob_true, prob_pred = calibration_curve(
            y_arr == k, p_arr[:, k], n_bins=n_bins, strategy="uniform"
        )
        out[name.lower()] = {"prob_pred": prob_pred.tolist(), "prob_true": prob_true.tolist()}
    return out


def curves_within_bands(
    y: npt.ArrayLike,
    p: npt.ArrayLike,
    n_bins: int = CURVE_BINS,
    n_boot: int = N_BOOT,
    seed: int = 0,
) -> dict[str, Any]:
    """Does every well-populated bin's mean predicted probability lie inside the bootstrap 95%
    interval of the observed frequency in that bin? Checked per class (one-vs-rest)."""
    y_arr, p_arr = np.asarray(y), np.asarray(p, dtype="float64")
    rng = np.random.default_rng(seed)
    bins_checked, misses = 0, []
    for k, name in enumerate(CLASSES):
        b = np.minimum((p_arr[:, k] * n_bins).astype("int64"), n_bins - 1)
        hit = (y_arr == k).astype("float64")
        for j in range(n_bins):
            rows = np.flatnonzero(b == j)
            if len(rows) < MIN_BIN_ROWS:
                continue
            bins_checked += 1
            draws = rng.choice(hit[rows], size=(n_boot, len(rows)), replace=True).mean(axis=1)
            lo, hi = np.quantile(draws, [0.025, 0.975])
            predicted = float(p_arr[rows, k].mean())
            if not lo <= predicted <= hi:
                misses.append({"class": name, "bin": j, "predicted": predicted, "lo": lo, "hi": hi})
    return {"ok": not misses, "bins_checked": bins_checked, "misses": misses}


def reliability_verdict(
    metrics: dict[str, Any], climatology_log_loss: float, bands: dict[str, Any]
) -> dict[str, Any]:
    checks = {
        "ece_ok": bool(metrics["ece"] <= MAX_ECE),
        "beats_climatology": bool(metrics["log_loss"] < climatology_log_loss),
        "curves_in_bands": bool(bands["ok"]),
    }
    return {"reliable": all(checks.values()), **checks}


@dataclass
class CalibrationResult:
    model_name: str
    chosen: str
    calibrated: Any  # the estimator to serve: calibrator (or the model itself for 'none')
    holdout: dict[str, dict[str, Any]]  # method → metrics on the held-out quarter
    verdict: dict[str, Any]
    curves: dict[str, Any]
    bands: dict[str, Any]
    rows: dict[str, Any] = field(default_factory=dict)


def calibrate(
    model: Any,
    climatology: Any,
    calib: pd.DataFrame,
    features: tuple[str, ...],
    model_name: str,
    embargo_days: int = 5,
    methods: tuple[str, ...] = METHODS,
    seed: int = 0,
) -> CalibrationResult:
    """Fit every method on the first 75% of `calib`, compare on the last 25%, pick one."""
    calib = calib.reset_index(drop=True)
    fit_idx, hold_idx = holdout_tail(
        calib["date"], calib["label_end"], HOLDOUT_FRACTION, embargo_days
    )
    x_fit, y_fit = xy(calib.iloc[fit_idx], features)
    x_hold, y_hold = xy(calib.iloc[hold_idx], features)
    reference = climatology.predict_proba(x_hold)

    fitted: dict[str, Any] = {}
    holdout: dict[str, dict[str, Any]] = {}
    for method in methods:
        fitted[method] = fit_calibrator(model, x_fit, y_fit, method)
        p = np.asarray(fitted[method].predict_proba(x_hold), dtype="float64")
        holdout[method] = evaluate(y_hold, p, reference)

    best_ll = min(m["log_loss"] for m in holdout.values())
    tied = [k for k, m in holdout.items() if m["log_loss"] <= best_ll + TIE]
    chosen = min(tied, key=lambda k: holdout[k]["ece"])
    p_best = np.asarray(fitted[chosen].predict_proba(x_hold), dtype="float64")
    bands = curves_within_bands(y_hold, p_best, seed=seed)
    clim_ll = evaluate(y_hold, reference)["log_loss"]
    dates = calib["date"]
    return CalibrationResult(
        model_name=model_name,
        chosen=chosen,
        calibrated=fitted[chosen],
        holdout=holdout,
        verdict=reliability_verdict(holdout[chosen], clim_ll, bands),
        curves={
            "before": reliability_curves(y_hold, holdout_probs(model, x_hold)),
            "after": reliability_curves(y_hold, p_best),
        },
        bands=bands,
        rows={
            "fit": {
                "rows": len(fit_idx),
                "start": str(dates.iloc[fit_idx].min().date()),
                "end": str(dates.iloc[fit_idx].max().date()),
            },
            "holdout": {
                "rows": len(hold_idx),
                "start": str(dates.iloc[hold_idx].min().date()),
                "end": str(dates.iloc[hold_idx].max().date()),
            },
        },
    )


def holdout_probs(model: Any, x: np.ndarray) -> npt.NDArray[np.float64]:
    p = np.asarray(model.predict_proba(x), dtype="float64")
    if p.shape[1] != N_CLASSES:
        raise ValueError("model must predict 3 classes")
    return p
