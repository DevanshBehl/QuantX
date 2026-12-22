"""Walk-forward out-of-sample predictions for backtesting (plan §11.4).

For every year Y from `first_year` on, a fresh model is fitted with the selected recipe
(model type, hyperparameters, calibration method; no tuning) on an expanding window:

    fit         all labelled rows dated before Y − 1, whose label ends before Y − 1 (purged)
    calibrate   year Y − 1 (embargoed after the fit window, purged before Y):
                the calibrator is fitted on its first 75%, and its last 25% judges
                reliability, exactly as for the deployed model (calibrate.calibrate)
    predict     every row of year Y with complete features

so each prediction comes from a model that saw only the past. Each fold also stores what the
system would have known at the time: its reliability verdict, the feature ranges of its fit
window (for FEATURE_OUT_OF_RANGE) and its class returns μ (estimated on the calibration year).

Rows from the locked test period are *predicted* here (and used to fit later folds), as the
plan's walk-forward design requires. No choice is made on them: evaluating those predictions is
the final evaluation (Week 13), see D44.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from app.core.config import AppConfig
from app.decision.batch import data_ok
from app.decision.expected_return import estimate_class_returns
from app.features.feature_pipeline import Dataset
from app.prediction.calibration.abstention import (
    Context,
    abstain,
    feature_ranges,
    history_counts,
    out_of_range,
)
from app.prediction.calibration.calibrate import calibrate
from app.prediction.models import make_climatology, make_logreg
from app.prediction.training import fit_xgb, xy

log = logging.getLogger(__name__)

# Columns kept per prediction: enough to rebuild decision-engine inputs without the dataset.
CARRIED = (
    "symbol",
    "asset_type",
    "date",
    "close",
    "quality_flags",
    "has_features",
    "rsi_14",
    "atr_pct_14",
    "tau",
    "fwd_ret",
    "label",
    "label_end",
)


@dataclass
class Recipe:
    model_type: str  # logreg | xgb
    params: dict[str, Any]
    calibration: str  # sigmoid | isotonic | none
    seed: int = 42

    @classmethod
    def from_metadata(cls, meta: dict[str, Any]) -> Recipe:
        return cls(
            meta["model_type"],
            dict(meta["params"]),
            meta.get("calibration") or "none",
            int(meta.get("seed", 42)),
        )


@dataclass
class Fold:
    year: int
    fit_rows: int
    fit_end: str
    calib_start: str
    calib_end: str
    predict_rows: int
    reliable: bool
    verdict: dict[str, Any]
    holdout_metrics: dict[str, Any]
    class_returns: dict[str, Any]
    abstain_share: float
    info: dict[str, Any] = field(default_factory=dict)


def _fit(recipe: Recipe, rows: pd.DataFrame, features: tuple[str, ...], embargo: int) -> Any:
    if recipe.model_type == "logreg":
        x, y = xy(rows, features)
        return make_logreg(c=float(recipe.params["C"]), seed=recipe.seed).fit(x, y)
    if recipe.model_type == "xgb":
        model, _ = fit_xgb(rows, features, recipe.seed, embargo, recipe.params)
        return model
    raise ValueError(f"unknown model type {recipe.model_type!r}")


def walk_forward(
    ds: Dataset,
    recipe: Recipe,
    cfg: AppConfig,
    first_year: int,
    last_year: int | None = None,
) -> tuple[pd.DataFrame, list[Fold]]:
    """Out-of-sample predictions for `first_year` … `last_year` (default: the newest data)."""
    f = ds.frame
    features = ds.feature_columns
    embargo = cfg.splits.embargo_days
    labelled = f.loc[f["has_features"] & f["has_label"]]
    history = pd.Series(history_counts(f), index=f.index)
    last_year = last_year or int(f["date"].max().year)
    parts, folds = [], []
    for year in range(first_year, last_year + 1):
        start = pd.Timestamp(year=year, month=1, day=1)
        cal_start = pd.Timestamp(year=year - 1, month=1, day=1)
        fit_rows = labelled.loc[
            (labelled["date"] < cal_start) & (labelled["label_end"] < cal_start)
        ]
        cal_lo = np.busday_offset(np.datetime64(cal_start.date()), embargo, roll="forward")
        cal_rows = labelled.loc[
            (labelled["date"] >= pd.Timestamp(cal_lo)) & (labelled["label_end"] < start)
        ]
        pred_rows = f.loc[
            f["has_features"]
            & (f["date"] >= start)
            & (f["date"] < pd.Timestamp(year=year + 1, month=1, day=1))
        ]
        if fit_rows.empty or cal_rows.empty or pred_rows.empty:
            log.warning("walk-forward %s skipped: not enough rows", year)
            continue
        model = _fit(recipe, fit_rows, features, embargo)
        x_fit, y_fit = xy(fit_rows, features)
        clim = make_climatology().fit(x_fit, y_fit)
        res = calibrate(
            model,
            clim,
            cal_rows,
            features,
            f"{recipe.model_type}-{year}",
            embargo,
            methods=(recipe.calibration,),
            seed=recipe.seed,
        )
        reliable = bool(res.verdict["reliable"])
        probs = np.asarray(
            res.calibrated.predict_proba(pred_rows[list(features)].to_numpy("float64")),
            dtype="float64",
        )
        ranges = feature_ranges(fit_rows, features)
        ctx = Context(
            history=history.loc[pred_rows.index].to_numpy(),
            data_ok=data_ok(pred_rows["quality_flags"]),
            feature_in_range=~out_of_range(pred_rows, ranges),
            model_reliable=reliable,
        )
        status, reasons = abstain(probs, cfg.abstention, ctx)
        mu = estimate_class_returns(cal_rows, cfg.labels.k, f"calibration year {year - 1}")
        part = pred_rows.loc[:, list(CARRIED)].copy()
        part["fold"] = year
        part["p_down"], part["p_side"], part["p_up"] = probs[:, 0], probs[:, 1], probs[:, 2]
        part["status"] = status
        part["reasons"] = [";".join(r) for r in reasons]
        part["model_reliable"] = reliable
        parts.append(part)
        folds.append(
            Fold(
                year=year,
                fit_rows=len(fit_rows),
                fit_end=str(fit_rows["date"].max().date()),
                calib_start=str(cal_rows["date"].min().date()),
                calib_end=str(cal_rows["date"].max().date()),
                predict_rows=len(pred_rows),
                reliable=reliable,
                verdict=res.verdict,
                holdout_metrics=res.holdout[recipe.calibration],
                class_returns=mu.to_dict(),
                abstain_share=float((status == "ABSTAIN").mean()),
            )
        )
        log.info("walk-forward %s: fit %d rows, reliable=%s", year, len(fit_rows), reliable)
    if not parts:
        return pd.DataFrame(columns=[*CARRIED, "fold"]), folds
    out = pd.concat(parts).sort_values(["date", "symbol"]).reset_index(drop=True)
    return out, folds


def reasons_list(value: object) -> list[str]:
    """Abstention reasons stored as 'A;B' → ['A', 'B']."""
    return [r for r in str(value).split(";") if r and r != "nan"] if value == value else []
