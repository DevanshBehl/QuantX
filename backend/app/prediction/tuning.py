"""Hyperparameter tuning with walk-forward cross-validation on train + val (plan §11.1–11.2).

**Folds.** The train and validation splits together (2010–2020) are cut into 5 equal date
blocks. Fold i trains on blocks 1…i and is scored on block i + 1, with purge and embargo at the
boundary (`walk_forward_folds`). Every candidate model, and climatology, is scored on the same
4 folds. The score is the mean validation log loss over the folds.

**Search.** A seeded random search with the plan's ranges, the minimal-dependency option the
plan allows instead of Optuna:

| Parameter | Range |
|---|---|
| max_depth | 2–6 |
| learning_rate | 0.01–0.1, log-uniform |
| min_child_weight | 1–20, log-uniform (rounded) |
| subsample, colsample_bytree | 0.5–1.0 |
| reg_lambda, reg_alpha | 0.001–10, log-uniform |

Trial 0 is the Week 5 default, so the search can only match or beat it. The number of trees is
not searched: inside each fold it is chosen by early stopping on the end of the fold's own
training data (as in `fit_xgb`). Logistic regression's C is searched on 13 values from 10⁻⁵
to 10, half a decade apart. The plan's range starts at 0.001, but on these folds the best C
sits below it (decision D25). Every trial is returned, so the number of configurations tried
is always reported (it matters for the deflated Sharpe ratio later).

The calibration split stays untouched for Week 7; the test split stays locked.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Final

import numpy as np
import pandas as pd

from app.features.splits import walk_forward_folds
from app.prediction.calibration.metrics import evaluate, log_loss
from app.prediction.models import XGB_DEFAULTS, make_climatology, make_logreg
from app.prediction.training import fit_xgb, xy

log = logging.getLogger(__name__)

N_FOLDS: Final = 4
LR_GRID: Final = tuple(float(c) for c in np.logspace(-5, 1, 13))  # 1e-5 … 10, half-decades
Fold = tuple[np.ndarray, np.ndarray]


def sample_xgb_params(rng: np.random.Generator) -> dict[str, Any]:
    def log_uniform(lo: float, hi: float) -> float:
        return float(np.exp(rng.uniform(np.log(lo), np.log(hi))))

    return {
        "max_depth": int(rng.integers(2, 7)),
        "learning_rate": log_uniform(0.01, 0.1),
        "min_child_weight": round(log_uniform(1, 20), 2),
        "subsample": float(rng.uniform(0.5, 1.0)),
        "colsample_bytree": float(rng.uniform(0.5, 1.0)),
        "reg_lambda": log_uniform(1e-3, 10),
        "reg_alpha": log_uniform(1e-3, 10),
    }


@dataclass
class Trial:
    number: int
    model: str
    params: dict[str, Any]
    fold_log_loss: list[float]
    n_estimators: list[int] = field(default_factory=list)
    seconds: float = 0.0

    @property
    def mean_log_loss(self) -> float:
        return float(np.mean(self.fold_log_loss))


@dataclass
class TuningResult:
    trials: list[Trial]
    folds: list[dict[str, Any]]  # date range and size of each fold
    climatology: Trial

    def best(self, model: str) -> Trial:
        return min((t for t in self.trials if t.model == model), key=lambda t: t.mean_log_loss)

    def table(self) -> pd.DataFrame:
        rows = []
        for t in [self.climatology, *self.trials]:
            row: dict[str, Any] = {
                "trial": t.number,
                "model": t.model,
                "mean_log_loss": t.mean_log_loss,
                **{f"fold_{i + 1}": v for i, v in enumerate(t.fold_log_loss)},
                "trees": "/".join(map(str, t.n_estimators)) if t.n_estimators else "",
                "seconds": round(t.seconds, 1),
            }
            row.update({k: v for k, v in t.params.items()})
            rows.append(row)
        return pd.DataFrame(rows)


def make_folds(rows: pd.DataFrame, n_folds: int, embargo_days: int) -> list[Fold]:
    return walk_forward_folds(rows["date"], rows["label_end"], n_folds, embargo_days)


def describe_folds(rows: pd.DataFrame, folds: list[Fold]) -> list[dict[str, Any]]:
    d = rows["date"].to_numpy()
    out = []
    for i, (tr, va) in enumerate(folds, 1):
        out.append(
            {
                "fold": i,
                "train_end": str(pd.Timestamp(d[tr].max()).date()),
                "val_start": str(pd.Timestamp(d[va].min()).date()),
                "val_end": str(pd.Timestamp(d[va].max()).date()),
                "train_rows": len(tr),
                "val_rows": len(va),
            }
        )
    return out


def _score(rows: pd.DataFrame, idx: np.ndarray, model: Any, features: tuple[str, ...]) -> float:
    x, y = xy(rows.iloc[idx], features)
    return log_loss(y, model.predict_proba(x))


def cv_climatology(rows: pd.DataFrame, folds: list[Fold], features: tuple[str, ...]) -> Trial:
    scores = []
    for tr, va in folds:
        x, y = xy(rows.iloc[tr], features)
        scores.append(_score(rows, va, make_climatology().fit(x, y), features))
    return Trial(-1, "climatology", {"alpha": 1.0}, scores)


def cv_logreg(
    rows: pd.DataFrame, folds: list[Fold], features: tuple[str, ...], c: float, seed: int
) -> list[float]:
    scores = []
    for tr, va in folds:
        x, y = xy(rows.iloc[tr], features)
        scores.append(_score(rows, va, make_logreg(c=c, seed=seed).fit(x, y), features))
    return scores


def cv_xgb(
    rows: pd.DataFrame,
    folds: list[Fold],
    features: tuple[str, ...],
    params: dict[str, Any],
    seed: int,
    embargo_days: int,
    n_jobs: int,
) -> tuple[list[float], list[int]]:
    scores, trees = [], []
    for tr, va in folds:
        model, info = fit_xgb(rows.iloc[tr], features, seed, embargo_days, params, n_jobs)
        scores.append(_score(rows, va, model, features))
        trees.append(int(info["n_estimators"]))
    return scores, trees


def tune(
    rows: pd.DataFrame,
    features: tuple[str, ...],
    seed: int,
    n_trials: int,
    embargo_days: int = 5,
    n_folds: int = N_FOLDS,
    n_jobs: int = -1,
    progress: Callable[[Trial], None] | None = None,
) -> TuningResult:
    """Score climatology, the LR grid and `n_trials` XGBoost settings on the same folds.

    `rows`: usable train + val rows, sorted by date (any order works; positions are used)."""
    rows = rows.reset_index(drop=True)
    folds = make_folds(rows, n_folds, embargo_days)
    trials: list[Trial] = []

    def record(trial: Trial) -> None:
        trials.append(trial)
        if progress:
            progress(trial)

    for i, c in enumerate(LR_GRID):
        started = time.perf_counter()
        scores = cv_logreg(rows, folds, features, c, seed)
        record(Trial(i, "logreg", {"C": c}, scores, seconds=time.perf_counter() - started))

    rng = np.random.default_rng(seed)
    for i in range(n_trials):
        params = dict(XGB_DEFAULTS) if i == 0 else sample_xgb_params(rng)
        started = time.perf_counter()
        scores, trees = cv_xgb(rows, folds, features, params, seed, embargo_days, n_jobs)
        record(Trial(i, "xgb", params, scores, trees, time.perf_counter() - started))

    return TuningResult(trials, describe_folds(rows, folds), cv_climatology(rows, folds, features))


def fold_metrics(
    rows: pd.DataFrame,
    folds: list[Fold],
    features: tuple[str, ...],
    make_model: Callable[[pd.DataFrame], Any],
) -> dict[str, Any]:
    """Full metrics of one model per fold (with climatology as reference), and their mean."""
    rows = rows.reset_index(drop=True)
    per_fold = []
    for tr, va in folds:
        train, val = rows.iloc[tr], rows.iloc[va]
        x_tr, y_tr = xy(train, features)
        x_va, y_va = xy(val, features)
        ref = make_climatology().fit(x_tr, y_tr).predict_proba(x_va)
        per_fold.append(evaluate(y_va, make_model(train).predict_proba(x_va), ref))
    keys = [k for k, v in per_fold[0].items() if isinstance(v, float)]
    mean = {k: float(np.nanmean([f[k] for f in per_fold])) for k in keys}
    return {"mean": mean, "folds": per_fold}
