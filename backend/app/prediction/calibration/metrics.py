"""How good are probability forecasts? (plan §13.2)

Every function takes integer labels `y` (0 = DOWN, 1 = SIDEWAYS, 2 = UP) and a probability
matrix `p` with one row per example and one column per class, in that order.

The probability scores are written out by hand, so each formula is readable here and the tests
can check it against hand-computed values:

* **Log loss**: −mean(ln p[i, y_i]). Punishes confident mistakes hard. Lower is better.
* **Brier score** (multiclass): mean over rows of Σ_k (p_ik − 1[y_i = k])². 0 is perfect; always
  predicting (1/3, 1/3, 1/3) scores 2/3. Lower is better.
* **ECE** (expected calibration error, top label): group rows by their highest probability into
  equal-width bins; ECE is the row-weighted average gap between that probability and how often
  the predicted class actually happened. 0 means "70% means 70%".
* **Skill scores**: 1 − score / score of a reference forecast (climatology). Above 0 means
  better than always predicting the base rates.
"""

from __future__ import annotations

from typing import Any, Final

import numpy as np
import numpy.typing as npt
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    roc_auc_score,
)

N_CLASSES: Final = 3
EPS: Final = 1e-15  # log loss clips probabilities to [EPS, 1 − EPS], as scikit-learn does
DEFAULT_BINS: Final = 15

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]


def _check(y: npt.ArrayLike, p: npt.ArrayLike) -> tuple[IntArray, FloatArray]:
    y_arr = np.asarray(y)
    p_arr = np.asarray(p, dtype="float64")
    if p_arr.ndim != 2 or p_arr.shape[1] != N_CLASSES:
        raise ValueError(f"probabilities must have shape (n, {N_CLASSES}), got {p_arr.shape}")
    if len(y_arr) != len(p_arr) or len(y_arr) == 0:
        raise ValueError("y and p must have the same, non-zero length")
    if not np.isin(y_arr, np.arange(N_CLASSES)).all():
        raise ValueError("labels must be 0 (DOWN), 1 (SIDEWAYS) or 2 (UP)")
    if not np.isfinite(p_arr).all() or (p_arr < 0).any():
        raise ValueError("probabilities must be finite and non-negative")
    if not np.allclose(p_arr.sum(axis=1), 1.0, atol=1e-6):
        raise ValueError("each row of probabilities must sum to 1")
    return y_arr.astype("int64"), p_arr


def one_hot(y: npt.ArrayLike) -> FloatArray:
    out: FloatArray = np.eye(N_CLASSES)[np.asarray(y, dtype="int64")]
    return out


def log_loss(y: npt.ArrayLike, p: npt.ArrayLike) -> float:
    y_arr, p_arr = _check(y, p)
    picked = np.clip(p_arr[np.arange(len(y_arr)), y_arr], EPS, 1 - EPS)
    return float(-np.log(picked).mean())


def brier_score(y: npt.ArrayLike, p: npt.ArrayLike) -> float:
    y_arr, p_arr = _check(y, p)
    return float(((p_arr - one_hot(y_arr)) ** 2).sum(axis=1).mean())


def _binned_gap(conf: FloatArray, hit: FloatArray, n_bins: int) -> float:
    """Σ_b (n_b / N) · |mean(hit in b) − mean(conf in b)| over equal-width bins on [0, 1]."""
    bins = np.minimum((conf * n_bins).astype("int64"), n_bins - 1)
    n = np.bincount(bins, minlength=n_bins)
    conf_sum = np.bincount(bins, weights=conf, minlength=n_bins)
    hit_sum = np.bincount(bins, weights=hit, minlength=n_bins)
    used = n > 0
    return float(np.abs(hit_sum[used] - conf_sum[used]).sum() / len(conf))


def ece(y: npt.ArrayLike, p: npt.ArrayLike, n_bins: int = DEFAULT_BINS) -> float:
    """Top-label expected calibration error."""
    y_arr, p_arr = _check(y, p)
    conf = p_arr.max(axis=1)
    hit = (p_arr.argmax(axis=1) == y_arr).astype("float64")
    return _binned_gap(conf, hit, n_bins)


def classwise_ece(y: npt.ArrayLike, p: npt.ArrayLike, n_bins: int = DEFAULT_BINS) -> float:
    """Mean over classes of the calibration gap of P(class k), using every row."""
    y_arr, p_arr = _check(y, p)
    return float(
        np.mean(
            [
                _binned_gap(p_arr[:, k], (y_arr == k).astype("float64"), n_bins)
                for k in range(N_CLASSES)
            ]
        )
    )


def skill(score: float, reference: float) -> float:
    """1 − score / reference: 0 = as good as the reference, 1 = perfect, < 0 = worse."""
    return float("nan") if reference == 0 else 1.0 - score / reference


def evaluate(
    y: npt.ArrayLike, p: npt.ArrayLike, reference: npt.ArrayLike | None = None
) -> dict[str, Any]:
    """Every metric for one set of forecasts. `reference` (e.g. climatology probabilities for
    the same rows) adds skill scores."""
    y_arr, p_arr = _check(y, p)
    pred = p_arr.argmax(axis=1)
    out: dict[str, Any] = {
        "n": int(len(y_arr)),
        "log_loss": log_loss(y_arr, p_arr),
        "brier": brier_score(y_arr, p_arr),
        "ece": ece(y_arr, p_arr),
        "classwise_ece": classwise_ece(y_arr, p_arr),
        "accuracy": float(accuracy_score(y_arr, pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_arr, pred)),
        "macro_f1": float(f1_score(y_arr, pred, average="macro", zero_division=0)),
        "roc_auc_ovr": _auc(y_arr, p_arr),
        "class_freq": (np.bincount(y_arr, minlength=N_CLASSES) / len(y_arr)).tolist(),
        "mean_prob": p_arr.mean(axis=0).tolist(),
        "confusion_matrix": confusion_matrix(y_arr, pred, labels=range(N_CLASSES)).tolist(),
    }
    if reference is not None:
        _, ref = _check(y_arr, reference)
        out["log_loss_skill"] = skill(out["log_loss"], log_loss(y_arr, ref))
        out["brier_skill"] = skill(out["brier"], brier_score(y_arr, ref))
    return out


def _auc(y: IntArray, p: FloatArray) -> float:
    """Macro one-vs-rest ROC-AUC; NaN when a class is absent (AUC is undefined then)."""
    if len(np.unique(y)) < N_CLASSES:
        return float("nan")
    return float(roc_auc_score(y, p, multi_class="ovr", average="macro", labels=range(N_CLASSES)))
