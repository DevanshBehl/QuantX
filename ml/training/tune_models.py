"""Tune logistic regression and XGBoost with walk-forward CV, then fit, save and register them.

Run from the repository root:

    backend/.venv/bin/python ml/training/tune_models.py               # full run (config budget)
    backend/.venv/bin/python ml/training/tune_models.py --trials 5    # quick run
    backend/.venv/bin/python ml/training/tune_models.py --no-save     # print results only

Steps:
1. build the dataset; take the usable train + val rows (2010–2020),
2. score climatology, the logistic-regression C grid and `models.xgb_trials` XGBoost settings on
   the same 4 walk-forward folds (app.prediction.tuning),
3. pick the lowest mean fold log loss for each model and compute its full fold metrics,
4. refit climatology and the two winners on all train + val rows (XGBoost single-threaded),
5. save artifacts, check that reloaded models reproduce their predictions exactly, register the
   logistic regression and XGBoost versions in the database (inactive until calibrated in
   Week 7), and log every trial in runs.csv,
6. write ml/evaluation/tuning.md and ml/evaluation/tuning_trials.csv.

The calibration and test splits are not read.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.core.config import REPO_ROOT, AppConfig, get_config, get_settings  # noqa: E402
from app.core.logging import configure_logging  # noqa: E402
from app.data.loader import load_snapshot  # noqa: E402
from app.database.init_db import init_db  # noqa: E402
from app.database.session import get_engine, get_sessionmaker  # noqa: E402
from app.features.feature_pipeline import Dataset, build_dataset  # noqa: E402
from app.features.splits import select  # noqa: E402
from app.prediction import registry  # noqa: E402
from app.prediction.artifacts import append_run, load_artifact, save_artifact  # noqa: E402
from app.prediction.models import make_climatology, make_logreg  # noqa: E402
from app.prediction.training import (  # noqa: E402
    FittedModel,
    fit_xgb,
    logreg_importance,
    xgb_importance,
    xy,
)
from app.prediction.tuning import Trial, fold_metrics, make_folds, tune  # noqa: E402
from reporting import fmt  # noqa: E402

log = logging.getLogger("tune_models")
EVAL_DIR = REPO_ROOT / "ml" / "evaluation"
SHOWN = {
    "log_loss": "Log loss",
    "log_loss_skill": "Log-loss skill",
    "brier": "Brier",
    "brier_skill": "Brier skill",
    "ece": "ECE",
    "accuracy": "Accuracy",
    "balanced_accuracy": "Balanced acc.",
    "roc_auc_ovr": "ROC-AUC",
}


def tuning_rows(ds: Dataset) -> pd.DataFrame:
    rows = pd.concat([select(ds.usable, "train"), select(ds.usable, "val")])
    return rows.sort_values(["date", "symbol"], kind="stable").reset_index(drop=True)


def final_models(
    rows: pd.DataFrame,
    features: tuple[str, ...],
    cfg: AppConfig,
    best_c: float,
    best_xgb: dict[str, Any],
) -> list[FittedModel]:
    x, y = xy(rows, features)
    seed = cfg.models.seed
    clim = FittedModel("climatology", make_climatology().fit(x, y), {"alpha": 1.0})
    lr = FittedModel("logreg", make_logreg(c=best_c, seed=seed).fit(x, y), {"C": best_c})
    model, info = fit_xgb(rows, features, seed, cfg.splits.embargo_days, best_xgb, n_jobs=1)
    xgb = FittedModel("xgb", model, best_xgb, info=info)
    lr.importance = logreg_importance(lr.model, features)
    xgb.importance = xgb_importance(xgb.model, features)
    return [clim, lr, xgb]


def write_report(
    result: Any,
    cv: dict[str, dict[str, Any]],
    models: list[FittedModel],
    ds: Dataset,
    saved: dict[str, str],
    seconds: float,
    n_rows: int,
) -> None:
    comparison = pd.DataFrame(
        {
            name: {label: m["mean"].get(k, np.nan) for k, label in SHOWN.items()}
            for name, m in cv.items()
        }
    ).T
    per_fold = pd.DataFrame(
        {name: [f["log_loss"] for f in m["folds"]] for name, m in cv.items()},
        index=[f"fold {i}" for i in range(1, len(result.folds) + 1)],
    )
    folds = pd.DataFrame(result.folds).set_index("fold")
    trials = result.table()
    xgb_trials = trials[trials["model"] == "xgb"].sort_values("mean_log_loss")
    params = [
        "max_depth",
        "learning_rate",
        "min_child_weight",
        "subsample",
        "colsample_bytree",
        "reg_lambda",
        "reg_alpha",
    ]
    top = xgb_trials.head(10).set_index("trial")[["mean_log_loss", "trees", *params]]
    top = top.astype({"max_depth": "int64"})
    lr = trials[trials["model"] == "logreg"]
    lr_grid = lr.set_index(lr["C"].map(lambda c: f"C = {c:.3g}"))[["mean_log_loss"]]
    xgb = models[2]
    imp = pd.DataFrame(
        {
            "XGBoost (gain share)": pd.Series(xgb.importance).head(10),
            "LogReg (mean abs. coef. share)": pd.Series(models[1].importance).reindex(
                pd.Series(xgb.importance).head(10).index
            ),
        }
    )
    best = result.best("xgb")
    lines = [
        "# Tuning: walk-forward cross-validation on train + val",
        "",
        "Generated by `ml/training/tune_models.py`. Do not edit by hand.",
        "",
        f"- Snapshot: `{ds.snapshot_sha256[:12]}…`; rows: {n_rows:,} (train + val, usable)",
        f"- Trials: {sum(t.model == 'xgb' for t in result.trials)} XGBoost, "
        f"{sum(t.model == 'logreg' for t in result.trials)} logistic regression "
        f"(C grid), 1 climatology",
        f"- Best XGBoost: trial {best.number}; final model: {xgb.info['n_estimators']} trees "
        f"(early stopping on train + val from {xgb.info['early_stopping_holdout_start']})",
        f"- Best logistic regression: C = {models[1].params['C']:g}",
        f"- Versions: {', '.join(f'`{v}`' for v in saved.values()) or 'not saved'}",
        f"- Run time: {seconds / 60:.1f} min",
        "",
        "## Folds",
        "",
        fmt(folds),
        "",
        "## Comparison (mean over the 4 validation folds)",
        "",
        fmt(comparison),
        "",
        "## Log loss per fold",
        "",
        fmt(per_fold),
        "",
        "## Top 10 XGBoost trials",
        "",
        fmt(top, 3),
        "",
        "## Logistic regression: C grid",
        "",
        fmt(lr_grid),
        "",
        "## Top 10 features of the final models",
        "",
        fmt(imp, 3),
        "",
    ]
    (EVAL_DIR / "tuning.md").write_text("\n".join(lines))
    trials.to_csv(EVAL_DIR / "tuning_trials.csv", index=False)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--snapshot", type=Path, help="snapshot folder (default: newest)")
    parser.add_argument("--trials", type=int, help="XGBoost trials (default: config)")
    parser.add_argument("--no-save", action="store_true", help="print results only")
    parser.add_argument("--note", default="", help="free text recorded in runs.csv")
    args = parser.parse_args()
    configure_logging("INFO")
    pd.set_option("display.width", 160)

    started = time.perf_counter()
    cfg = get_config()
    ds = build_dataset(load_snapshot(args.snapshot), cfg)
    features = ds.feature_columns
    rows = tuning_rows(ds)
    n_trials = args.trials or cfg.models.xgb_trials

    def progress(t: Trial) -> None:
        log.info(
            "%s trial %d: mean log loss %.5f (%.0fs)", t.model, t.number, t.mean_log_loss, t.seconds
        )

    result = tune(
        rows, features, cfg.models.seed, n_trials, cfg.splits.embargo_days, progress=progress
    )
    best_lr, best_xgb = result.best("logreg"), result.best("xgb")
    folds = make_folds(rows, len(result.folds), cfg.splits.embargo_days)
    seed, embargo = cfg.models.seed, cfg.splits.embargo_days
    cv = {
        "climatology": fold_metrics(
            rows, folds, features, lambda tr: make_climatology().fit(*xy(tr, features))
        ),
        "logreg": fold_metrics(
            rows,
            folds,
            features,
            lambda tr: make_logreg(c=best_lr.params["C"], seed=seed).fit(*xy(tr, features)),
        ),
        "xgb": fold_metrics(
            rows,
            folds,
            features,
            lambda tr: fit_xgb(tr, features, seed, embargo, best_xgb.params, n_jobs=-1)[0],
        ),
    }
    models = final_models(rows, features, cfg, best_lr.params["C"], best_xgb.params)
    for m in models:
        m.metrics["cv"] = cv[m.name]
    seconds = time.perf_counter() - started

    table = pd.DataFrame(
        {n: {lab: m["mean"].get(k) for k, lab in SHOWN.items()} for n, m in cv.items()}
    ).T
    print("\nWalk-forward CV (mean of 4 folds)\n" + table.round(4).to_string())
    print(
        f"\nbest C = {best_lr.params['C']:g}; best XGBoost trial {best_xgb.number}: "
        f"{best_xgb.params}"
    )

    saved: dict[str, str] = {}
    if not args.no_save:
        root = get_settings().quantx_artifact_dir
        x_all = rows.loc[:, list(features)].to_numpy(dtype="float64")
        init_db(get_engine())
        with get_sessionmaker()() as session:
            for m in models:
                meta = {
                    "model_type": m.name,
                    "params": m.params,
                    "seed": seed,
                    "feature_list": list(features),
                    "classes": ["DOWN", "SIDEWAYS", "UP"],
                    "data_snapshot_sha256": ds.snapshot_sha256,
                    "labels": ds.params["labels"],
                    "splits": ds.params["splits"],
                    "benchmark": ds.params["benchmark"],
                    "trained_on": "train+val",
                    "training_rows": {
                        "start": str(rows["date"].min().date()),
                        "end": str(rows["date"].max().date()),
                        "rows": len(rows),
                    },
                    "calibration": None,
                    "metrics": m.metrics,
                    "tuning": {
                        "method": "random search, walk-forward CV",
                        "folds": result.folds,
                        "trials": sum(t.model == m.name for t in result.trials),
                    },
                    "feature_importance": m.importance,
                    "training_info": m.info,
                }
                folder = save_artifact(m.model, m.name, meta, root)
                reloaded, stored = load_artifact(folder)
                if not np.array_equal(reloaded.predict_proba(x_all), m.model.predict_proba(x_all)):
                    log.error("%s: reloaded model does not reproduce its predictions", m.name)
                    return 1
                saved[m.name] = stored["version"]
                if m.name in registry.SERVABLE:
                    registry.register(session, folder, stored, cv[m.name]["mean"])
                append_run(
                    root,
                    {
                        "created_at": stored["created_at"],
                        "version": stored["version"],
                        "model": m.name,
                        "snapshot_sha256": ds.snapshot_sha256,
                        "git_commit": stored["git_commit"],
                        "params": m.params,
                        "val_log_loss": round(cv[m.name]["mean"]["log_loss"], 6),
                        "val_brier": round(cv[m.name]["mean"]["brier"], 6),
                        "val_ece": round(cv[m.name]["mean"]["ece"], 6),
                        "val_accuracy": round(cv[m.name]["mean"]["accuracy"], 6),
                        "kept": True,
                        "note": f"tuned, trained on train+val, CV metrics {args.note}",
                    },
                )
            session.commit()
            for t in result.trials:  # every configuration tried, including the discarded
                append_run(
                    root,
                    {
                        "created_at": stored["created_at"],
                        "version": "",
                        "model": t.model,
                        "snapshot_sha256": ds.snapshot_sha256,
                        "git_commit": stored["git_commit"],
                        "params": t.params,
                        "val_log_loss": round(t.mean_log_loss, 6),
                        "kept": False,
                        "note": f"tuning trial {t.number} (walk-forward CV) {args.note}",
                    },
                )
        write_report(result, cv, models, ds, saved, seconds, len(rows))
        log.info("saved %s; report: ml/evaluation/tuning.md", ", ".join(saved.values()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
