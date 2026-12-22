"""The three direction models (plan §11.1).

| Name | What it is | Role |
|---|---|---|
| `climatology` | Always predicts the training class frequencies | The bar every model must clear |
| `logreg` | Standardize → multinomial logistic regression | Interpretable baseline |
| `xgb` | Gradient-boosted trees (XGBoost), multi-class soft probabilities | Primary model |

All three are scikit-learn estimators with `fit(X, y)` and `predict_proba(X)`, returning
columns in the fixed class order DOWN, SIDEWAYS, UP. Labels are integers 0, 1, 2.
"""

from __future__ import annotations

from typing import Any, Final

import numpy as np
import numpy.typing as npt
from sklearn.base import BaseEstimator, ClassifierMixin
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

N_CLASSES: Final = 3
MODEL_NAMES: Final = ("climatology", "logreg", "xgb")

# First-fit XGBoost settings: shallow trees, slow learning, row and column subsampling. These
# are conservative middle-of-range values from the plan's search space (§11.1); Week 6 tunes them.
XGB_DEFAULTS: Final[dict[str, Any]] = {
    "max_depth": 3,
    "learning_rate": 0.05,
    "min_child_weight": 10,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "reg_lambda": 1.0,
    "reg_alpha": 0.0,
}
XGB_MAX_TREES: Final = 1000
XGB_EARLY_STOPPING: Final = 50


class Climatology(ClassifierMixin, BaseEstimator):  # type: ignore[misc]
    """Predicts the same probabilities for every row: the training class frequencies.

    `alpha` adds that many pseudo-counts to every class (Laplace smoothing), so no class ever
    gets probability 0, which would make log loss infinite.
    """

    def __init__(self, alpha: float = 1.0) -> None:
        self.alpha = alpha

    def fit(self, X: npt.ArrayLike, y: npt.ArrayLike) -> Climatology:  # noqa: N803
        y_arr = np.asarray(y, dtype="int64")
        counts = np.bincount(y_arr, minlength=N_CLASSES).astype("float64")
        self.class_prior_ = (counts + self.alpha) / (counts.sum() + N_CLASSES * self.alpha)
        self.classes_ = np.arange(N_CLASSES)
        self.n_features_in_ = np.asarray(X).shape[1]
        return self

    def predict_proba(self, X: npt.ArrayLike) -> npt.NDArray[np.float64]:  # noqa: N803
        return np.tile(self.class_prior_, (len(np.asarray(X)), 1))

    def predict(self, X: npt.ArrayLike) -> npt.NDArray[np.int64]:  # noqa: N803
        return self.predict_proba(X).argmax(axis=1)


def make_climatology() -> Climatology:
    return Climatology(alpha=1.0)


def make_logreg(c: float = 1.0, seed: int = 42) -> Pipeline:
    """Standardize every feature (fitted on training rows only, inside the pipeline), then a
    multinomial logistic regression with L2 penalty strength 1/c."""
    # scikit-learn 1.10 replaced C with alpha = 1/C; accept either version without warnings
    strength = {"alpha": 1.0 / c} if "alpha" in LogisticRegression().get_params() else {"C": c}
    return Pipeline(
        [
            ("scale", StandardScaler()),
            ("clf", LogisticRegression(max_iter=5000, random_state=seed, **strength)),
        ]
    )


def make_xgb(
    seed: int = 42,
    n_estimators: int = XGB_MAX_TREES,
    early_stopping_rounds: int | None = None,
    n_jobs: int = 1,
    **params: Any,
) -> XGBClassifier:
    """XGBoost for 3 classes. Unspecified parameters take XGB_DEFAULTS.

    `n_jobs=1` (default) is bit-for-bit reproducible everywhere (decision D23). Tuning may use
    more threads for speed; final models are always fitted single-threaded."""
    settings = {**XGB_DEFAULTS, **params}
    return XGBClassifier(
        objective="multi:softprob",
        num_class=N_CLASSES,
        n_estimators=n_estimators,
        early_stopping_rounds=early_stopping_rounds,
        eval_metric="mlogloss",
        tree_method="hist",
        random_state=seed,
        n_jobs=n_jobs,
        **settings,
    )
