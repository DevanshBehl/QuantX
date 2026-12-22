"""Fit the climatology, logistic-regression and XGBoost models and compare them (plan §11, P4).

Every model is fitted on the **train** split only and compared on the **validation** split. The
calibration split is reserved for Week 7, and the test split stays locked.

XGBoost needs to know when to stop adding trees. Choosing that number on the validation split
would make the validation score look better than it is, so it is chosen on the last 20% of
the training period instead (`holdout_tail`, with purge and embargo). The model is then refitted
on the whole training split with that number of trees.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd

from app.core.config import AppConfig
from app.features.feature_pipeline import Dataset
from app.features.splits import holdout_tail, select
from app.prediction.calibration.metrics import evaluate, log_loss
from app.prediction.models import (
    XGB_DEFAULTS,
    XGB_EARLY_STOPPING,
    make_climatology,
    make_logreg,
    make_xgb,
)

log = logging.getLogger(__name__)

EARLY_STOP_FRACTION = 0.2
EVAL_SPLITS = ("train", "val")


@dataclass
class FittedModel:
    name: str
    model: Any
    params: dict[str, Any]
    metrics: dict[str, dict[str, Any]] = field(default_factory=dict)  # split → metrics
    importance: dict[str, float] = field(default_factory=dict)
    info: dict[str, Any] = field(default_factory=dict)

    def predict_proba(self, frame: pd.DataFrame, features: tuple[str, ...]) -> np.ndarray:
        return np.asarray(self.model.predict_proba(xy(frame, features)[0]), dtype="float64")


def xy(frame: pd.DataFrame, features: tuple[str, ...]) -> tuple[np.ndarray, np.ndarray]:
    """Feature matrix and integer labels from dataset rows."""
    x = frame.loc[:, list(features)].to_numpy(dtype="float64")
    y = frame["label"].to_numpy(dtype="float64")
    return x, np.nan_to_num(y, nan=-1).astype("int64")


def fit_xgb(
    train: pd.DataFrame,
    features: tuple[str, ...],
    seed: int,
    embargo_days: int,
    params: dict[str, Any] | None = None,
    n_jobs: int = 1,
) -> tuple[Any, dict[str, Any]]:
    """Early stopping on the tail of the training period, then a refit on all of it."""
    params = {**XGB_DEFAULTS, **(params or {})}
    x, y = xy(train, features)
    head, tail = holdout_tail(train["date"], train["label_end"], EARLY_STOP_FRACTION, embargo_days)
    probe = make_xgb(seed, early_stopping_rounds=XGB_EARLY_STOPPING, n_jobs=n_jobs, **params)
    probe.fit(x[head], y[head], eval_set=[(x[tail], y[tail])], verbose=False)
    n_trees = int(probe.best_iteration) + 1
    model = make_xgb(seed, n_estimators=n_trees, n_jobs=n_jobs, **params).fit(x, y)
    info = {
        "n_estimators": n_trees,
        "early_stopping_logloss": float(probe.best_score),
        "early_stopping_rows": {"fit": int(len(head)), "holdout": int(len(tail))},
        "early_stopping_holdout_start": str(train["date"].iloc[tail].min().date()),
    }
    return model, info


def train_baselines(
    ds: Dataset, cfg: AppConfig, xgb_params: dict[str, Any] | None = None
) -> list[FittedModel]:
    """Fit all three models on train; evaluate each on train and validation."""
    features = ds.feature_columns
    seed = cfg.models.seed
    rows = {name: select(ds.usable, name) for name in EVAL_SPLITS}
    train = rows["train"]
    x, y = xy(train, features)
    log.info("training on %d rows, %d features", len(train), len(features))

    clim = FittedModel("climatology", make_climatology().fit(x, y), {"alpha": 1.0})
    lr = FittedModel("logreg", make_logreg(c=1.0, seed=seed).fit(x, y), {"C": 1.0})
    xgb_model, xgb_info = fit_xgb(train, features, seed, cfg.splits.embargo_days, xgb_params)
    xgb = FittedModel("xgb", xgb_model, {**XGB_DEFAULTS, **(xgb_params or {})}, info=xgb_info)
    models = [clim, lr, xgb]

    for split, frame in rows.items():
        _, y_split = xy(frame, features)
        reference = clim.predict_proba(frame, features)
        for m in models:
            m.metrics[split] = evaluate(y_split, m.predict_proba(frame, features), reference)

    lr.importance = logreg_importance(lr.model, features)
    xgb.importance = xgb_importance(xgb.model, features)
    return models


def logreg_importance(model: Any, features: tuple[str, ...]) -> dict[str, float]:
    """Mean |coefficient| over the three classes. Features are standardized inside the
    pipeline, so coefficients are comparable: the effect of a one-standard-deviation change."""
    coef = np.abs(model.named_steps["clf"].coef_).mean(axis=0)
    return _normalized(dict(zip(features, coef.tolist(), strict=True)))


def xgb_importance(model: Any, features: tuple[str, ...]) -> dict[str, float]:
    """Total gain per feature (how much the splits on it reduced the loss), as shares of 1."""
    gain = model.get_booster().get_score(importance_type="total_gain")
    return _normalized({f: float(gain.get(f"f{i}", 0.0)) for i, f in enumerate(features)})


def _normalized(values: dict[str, float]) -> dict[str, float]:
    total = sum(values.values()) or 1.0
    ranked = sorted(values.items(), key=lambda kv: kv[1], reverse=True)
    return {k: v / total for k, v in ranked}


def breakdown(
    frame: pd.DataFrame,
    probs: dict[str, npt.NDArray[np.float64]],
    by: str | pd.Series,
) -> pd.DataFrame:
    """Log loss of each model's probabilities per group (e.g. asset type or year)."""
    groups = frame[by] if isinstance(by, str) else by
    y = frame["label"].to_numpy(dtype="int64")
    out: dict[str, dict[Any, float]] = {}
    for name, p in probs.items():
        out[name] = {
            g: log_loss(y[mask], p[mask])
            for g in sorted(groups.unique())
            if (mask := (groups == g).to_numpy()).any()
        }
    table = pd.DataFrame(out)
    table.insert(0, "rows", groups.value_counts().reindex(table.index))
    return table
