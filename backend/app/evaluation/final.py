"""The final evaluation on the locked test split (plan §11.2 step 10, Week 13).

The test split is read **once**. Everything evaluated on it is frozen before it is read and
written to a pre-registration record; a lock file then records that the unlock happened, so a
second run is refused unless explicitly acknowledged (it would turn the test set into a second
validation set).

Nothing is fitted on test data. The only thing fitted here is climatology (class base rates),
on the train and validation labels, the same reference the skill scores used during development.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from app.core.config import AppConfig
from app.decision.batch import data_ok
from app.features.splits import select
from app.prediction.calibration.abstention import (
    REASONS,
    Context,
    abstain,
    history_counts,
    out_of_range,
)
from app.prediction.calibration.calibrate import (
    MAX_ECE,
    curves_within_bands,
    reliability_curves,
    reliability_verdict,
)
from app.prediction.calibration.metrics import evaluate, log_loss
from app.prediction.models import make_climatology
from app.prediction.training import xy

LOCK_FILE = "LOCK.json"
PREREGISTRATION_FILE = "preregistration.json"


class AlreadyEvaluated(RuntimeError):
    """The locked test split has been evaluated before."""


# ---------------------------------------------------------------- the one-time lock


def read_lock(folder: Path) -> dict[str, Any] | None:
    path = folder / LOCK_FILE
    return json.loads(path.read_text()) if path.exists() else None


def unlock(folder: Path, record: dict[str, Any], acknowledge_rerun: bool = False) -> dict[str, Any]:
    """Write the pre-registration and the lock *before* any test row is read. Refuses a second
    unlock unless `acknowledge_rerun`; a rerun is recorded, not hidden."""
    folder.mkdir(parents=True, exist_ok=True)
    previous = read_lock(folder)
    if previous is not None and not acknowledge_rerun:
        raise AlreadyEvaluated(
            f"The test split was already evaluated at {previous['unlocked_at']} "
            f"(commit {previous.get('git_commit')}). Evaluating it again would make it a "
            "second validation set."
        )
    now = datetime.now(UTC).isoformat(timespec="seconds")
    (folder / PREREGISTRATION_FILE).write_text(json.dumps(record, indent=2, default=str) + "\n")
    runs = (previous or {}).get("runs", []) + [now]
    lock = {
        "unlocked_at": runs[0],
        "runs": runs,
        "git_commit": record.get("git_commit"),
        "reruns_acknowledged": len(runs) - 1,
    }
    (folder / LOCK_FILE).write_text(json.dumps(lock, indent=2) + "\n")
    return lock


# ---------------------------------------------------------------- models on the test split


@dataclass
class FrozenModel:
    version: str
    model_type: str
    calibration: str | None
    is_reliable: bool
    estimator: Any
    meta: dict[str, Any]


def locked_test_rows(usable: pd.DataFrame) -> pd.DataFrame:
    """The locked test split. This is the only call in the project with confirm_final=True."""
    return select(usable, "test", confirm_final=True)


def climatology_probs(usable: pd.DataFrame, features: tuple[str, ...], n: int) -> np.ndarray:
    """Base rates from the train and validation labels, as n identical rows."""
    dev = pd.concat([select(usable, "train"), select(usable, "val")])
    x, y = xy(dev, features)
    clim = make_climatology().fit(x, y)
    return np.asarray(clim.predict_proba(np.zeros((n, len(features)))), dtype="float64")


def model_section(
    usable: pd.DataFrame,
    test: pd.DataFrame,
    features: tuple[str, ...],
    models: list[FrozenModel],
    cfg: AppConfig,
) -> dict[str, Any]:
    """Every frozen model scored on the same test rows, against climatology."""
    x, y = xy(test, features)
    clim = climatology_probs(usable, features, len(test))
    clim_ll = log_loss(y, clim)
    history = history_counts(usable).astype("int64")
    hist = pd.Series(history, index=usable.index).loc[test.index].to_numpy()
    out: dict[str, Any] = {
        "rows": int(len(test)),
        "start": test["date"].min().date().isoformat(),
        "end": test["date"].max().date().isoformat(),
        "assets": int(test["symbol"].nunique()),
        "climatology": {**evaluate(y, clim, clim), "base_rates": clim[0].tolist()},
        "models": {},
    }
    for m in models:
        cols = list(m.meta.get("feature_list", features))
        p = np.asarray(m.estimator.predict_proba(test[cols].to_numpy("float64")), dtype="float64")
        metrics = evaluate(y, p, clim)
        bands = curves_within_bands(y, p)
        ranges = m.meta.get("feature_ranges")
        status, reasons = abstain(
            p,
            cfg.abstention,
            Context(
                history=hist,
                data_ok=data_ok(test["quality_flags"]),
                feature_in_range=~out_of_range(test, ranges) if ranges else None,
                model_reliable=m.is_reliable,
            ),
        )
        # what the probability rules alone would keep (the reliability gate aside)
        prob_status, _ = abstain(
            p,
            cfg.abstention,
            Context(
                history=hist,
                data_ok=data_ok(test["quality_flags"]),
                feature_in_range=~out_of_range(test, ranges) if ranges else None,
                model_reliable=True,
            ),
        )
        kept = prob_status == "OK"
        out["models"][m.version] = {
            "model_type": m.model_type,
            "calibration": m.calibration,
            "was_reliable_on_calibration": m.is_reliable,
            "metrics": metrics,
            "verdict_on_test": reliability_verdict(metrics, clim_ll, bands),
            "bands": bands,
            "curves": reliability_curves(y, p),
            "abstention": {
                "abstain_share": float(np.mean(status == "ABSTAIN")),
                "reason_share": {r: float(np.mean([r in rs for rs in reasons])) for r in REASONS},
                "kept_by_probability_rules": float(kept.mean()),
                "accuracy_when_kept": float((p[kept].argmax(axis=1) == y[kept]).mean())
                if kept.any()
                else None,
            },
        }
    return out


def objectives(section: dict[str, Any]) -> dict[str, Any]:
    """Objective O3 (plan §3) on the test set: XGBoost log loss below logistic regression and
    climatology, and calibrated ECE ≤ 0.05."""
    by_type = {v["model_type"]: (k, v) for k, v in section["models"].items()}
    clim_ll = section["climatology"]["log_loss"]
    out: dict[str, Any] = {"max_ece": MAX_ECE, "climatology_log_loss": clim_ll}
    if "xgb" in by_type:
        xv, x = by_type["xgb"]
        ll = x["metrics"]["log_loss"]
        out["xgb_beats_climatology"] = bool(ll < clim_ll)
        if "logreg" in by_type:
            out["xgb_beats_logreg"] = bool(ll < by_type["logreg"][1]["metrics"]["log_loss"])
        out["xgb_ece_ok"] = bool(x["metrics"]["ece"] <= MAX_ECE)
        out["met"] = all(out[k] for k in ("xgb_beats_climatology", "xgb_ece_ok")) and out.get(
            "xgb_beats_logreg", True
        )
    return out


# ---------------------------------------------------------------- walk-forward forecasts


def walk_forward_section(
    preds: pd.DataFrame, test: pd.DataFrame, clim: np.ndarray
) -> dict[str, Any]:
    """The walk-forward forecasts (each made by a model fitted only on earlier years) scored on
    the test rows they cover, overall and per yearly fold."""
    keys = test[["symbol", "date", "label"]].merge(
        preds, on=["symbol", "date"], how="inner", suffixes=("", "_wf")
    )
    if keys.empty:
        return {"rows": 0}
    y = keys["label"].astype("int64").to_numpy()
    p = keys[["p_down", "p_side", "p_up"]].to_numpy("float64")
    ref = np.repeat(clim[:1], len(keys), axis=0)
    folds = {}
    for year, idx in keys.groupby("fold").groups.items():
        rows = keys.index.get_indexer(idx)
        m = evaluate(y[rows], p[rows], ref[rows])
        folds[int(year)] = {
            k: m[k] for k in ("n", "log_loss", "brier", "ece", "accuracy", "log_loss_skill")
        }
    return {
        "rows": int(len(keys)),
        "metrics": evaluate(y, p, ref),
        "folds": folds,
        "abstain_share": float((keys["status"] == "ABSTAIN").mean()),
    }


# ---------------------------------------------------------------- anomaly detector


def detector_section(
    table: pd.DataFrame, cuts: list[float], test_start: pd.Timestamp
) -> dict[str, Any]:
    """Alert rates on the test period against the development period. There are no labels for
    real manipulation, so this measures stability of the alert rate, not accuracy."""
    scored = table.dropna(subset=["sas"])
    out = {}
    for name, part in (
        ("development", scored.loc[scored["date"] < test_start]),
        ("test", scored.loc[scored["date"] >= test_start]),
    ):
        years = (
            part.groupby("symbol")["date"].agg(lambda d: (d.max() - d.min()).days / 365.25).sum()
        )
        out[name] = {
            "asset_years": float(years),
            **{f"days_at_or_above_{int(c)}": int((part["sas"] >= c).sum()) for c in cuts},
            **{f"share_at_or_above_{int(c)}": float((part["sas"] >= c).mean()) for c in cuts},
        }
    return out
