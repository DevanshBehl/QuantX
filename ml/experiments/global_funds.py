"""Train and judge the experimental model for index funds listed outside the US.

    backend/.venv/bin/python scripts/ingest.py --funds            # once: bars and their snapshot
    backend/.venv/bin/python ml/experiments/global_funds.py
    backend/.venv/bin/python ml/experiments/global_funds.py --no-save   # print only

The protocol is in app/prediction/global_funds.py. Writes ml/evaluation/global_funds.md and one
artifact under ml/artifacts/funds/. The main model, its registry entry and its reports are not
touched, and the locked test split is not read.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "ml" / "training"))

from app.core.config import get_config, get_settings  # noqa: E402
from app.core.logging import configure_logging  # noqa: E402
from app.data.loader import SnapshotData, load_snapshot  # noqa: E402
from app.data.snapshot import latest_snapshot  # noqa: E402
from app.features.feature_pipeline import build_dataset  # noqa: E402
from app.features.splits import select  # noqa: E402
from app.prediction import global_funds as gf  # noqa: E402
from app.prediction.artifacts import load_artifact, save_artifact  # noqa: E402
from app.prediction.calibration.abstention import feature_ranges  # noqa: E402
from app.prediction.calibration.calibrate import calibrate  # noqa: E402
from app.prediction.training import xy  # noqa: E402
from reporting import fmt  # noqa: E402

REPORT = ROOT / "ml" / "evaluation" / "global_funds.md"
SHOWN = {
    "log_loss": "Log loss",
    "log_loss_skill": "Skill vs base rates",
    "ece": "ECE",
    "accuracy": "Accuracy",
    "roc_auc_ovr": "ROC-AUC",
}


def tuned(root: Path, model: str) -> tuple[dict[str, Any], str]:
    """The settings tuned for the main model (newest uncalibrated version)."""
    found = [load_artifact(p.parent)[1] for p in (root / model).glob("*/metadata.json")]
    found = [m for m in found if not m.get("calibration") and "tuning" in m]
    if not found:
        raise SystemExit(f"no tuned {model}: run ml/training/tune_models.py first")
    meta = max(found, key=lambda m: m["created_at"])
    return meta["params"], meta["version"]


def same_day(data: SnapshotData) -> SnapshotData:
    """The wrong join (same-date SPY), only to measure how much the leak would have helped."""
    assets = {s: {**a, "timezone": None} for s, a in data.assets.items()}
    return replace(data, assets=assets)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--snapshot", type=Path, help="main snapshot folder (default: newest)")
    parser.add_argument("--no-save", action="store_true", help="print results only")
    args = parser.parse_args()
    configure_logging("WARNING")
    cfg, settings = get_config(), get_settings()
    root = settings.quantx_artifact_dir
    seed, embargo = cfg.models.seed, cfg.splits.embargo_days

    folder = latest_snapshot(settings.quantx_snapshot_dir / gf.FOLDER)
    if folder is None:
        raise SystemExit("no funds snapshot: run scripts/ingest.py --funds first")
    main_snap, fund_snap = load_snapshot(args.snapshot), load_snapshot(folder)
    data = gf.merge(main_snap, fund_snap)
    funds = set(fund_snap.bars)
    ds = build_dataset(data, cfg)
    features = ds.feature_columns
    rows = gf.development_rows(ds.usable)
    params, source = {}, {}
    for m in ("logreg", "xgb"):
        params[m], source[m] = tuned(root, m)

    results, bounds = {}, {}
    for c in gf.CANDIDATES:
        results[c.name], gains = gf.cross_validate(c, rows, funds, features, params, seed, embargo)
        bounds[c.name] = (gains["gain"].mean(), *gf.block_bootstrap(gains))
    best = next(c for c in gf.CANDIDATES if c.name == gf.select_best(results))

    leak_rows = gf.development_rows(build_dataset(same_day(data), cfg).usable)
    leak = {
        c.name: gf.cross_validate(c, leak_rows, funds, features, params, seed, embargo)[0]
        for c in gf.CANDIDATES
    }

    train = gf.training_rows(rows, funds, best.trained_on)
    model = gf.fit(best, train, features, params, seed, embargo)
    clim = gf.fund_climatology(rows, funds, features)
    calib = gf.training_rows(select(ds.usable, "calib"), funds, "funds")
    result = calibrate(model, clim, calib, features, best.name, embargo, seed=seed)

    cv = pd.DataFrame(
        {n: {lab: r["mean"].get(k) for k, lab in SHOWN.items()} for n, r in results.items()}
    ).T
    gain = pd.DataFrame(bounds, index=["Mean gain", "95% low", "95% high"]).T
    leaky = pd.DataFrame(
        {
            n: {
                "Skill, earlier SPY session (used)": results[n]["mean"]["log_loss_skill"],
                "Skill, same-date SPY (leak)": leak[n]["mean"]["log_loss_skill"],
            }
            for n in results
        }
    ).T
    hold = pd.DataFrame(
        {m: {lab: v.get(k, np.nan) for k, lab in SHOWN.items()} for m, v in result.holdout.items()}
    ).T
    per_fold = pd.DataFrame(
        {n: [f["log_loss_skill"] for f in r["folds"]] for n, r in results.items()},
        index=[f"fold {i}" for i in range(1, gf.N_FOLDS + 1)],
    )
    counts = (
        ds.usable.loc[ds.usable["symbol"].isin(funds) & ds.usable["split"].ne("test")]
        .groupby(["symbol", "split"])
        .size()
        .unstack(fill_value=0)
    )
    for t in (cv, gain, per_fold, leaky, hold, counts):
        print(t.round(4).to_string(), "\n")
    v = result.verdict
    print("best:", best.name, "| calibration:", result.chosen, "| verdict:", v, result.rows)
    if args.no_save:
        return 0

    meta = {
        "model_type": best.model_type,
        "experiment": gf.NAME,
        "candidate": best.name,
        "candidate_trained_on": best.trained_on,
        "params": params[best.model_type],
        "params_from": source[best.model_type],
        "seed": seed,
        "feature_list": list(features),
        "classes": ["DOWN", "SIDEWAYS", "UP"],
        "funds": sorted(funds),
        "data_snapshot_sha256": ds.snapshot_sha256,
        "snapshots": {"main": main_snap.sha256, "funds": fund_snap.sha256},
        "labels": ds.params["labels"],
        "splits": ds.params["splits"],
        "benchmark": ds.params["benchmark"],
        "calibration": result.chosen,
        "calibration_rows": result.rows,
        "calibration_holdout_metrics": result.holdout[result.chosen],
        "reliability": v | {"bands": result.bands},
        "cv": results[best.name]["mean"],
        "cv_gain": dict(zip(("mean", "low", "high"), bounds[best.name], strict=True)),
        "feature_ranges": feature_ranges(train, features),
    }
    saved = save_artifact(result.calibrated, gf.NAME, meta, root / gf.FOLDER, suffix=result.chosen)
    x_hold, _ = xy(calib, features)
    if not np.array_equal(
        load_artifact(saved)[0].predict_proba(x_hold), result.calibrated.predict_proba(x_hold)
    ):
        print("error: the reloaded model does not reproduce its predictions", file=sys.stderr)
        return 1
    lo, hi = bounds[best.name][1:]
    beats = "is above zero" if lo > 0 else "includes zero" if hi >= 0 else "is below zero"
    lines = [
        "# Experiment: index funds listed outside the US",
        "",
        "Generated by `ml/experiments/global_funds.py`. Do not edit by hand.",
        "",
        "Separate from the main model, which it does not change. The locked test split was "
        "not read.",
        "",
        f"- Funds: {', '.join(f'{s} ({cfg.funds.get(s, s)})' for s in sorted(funds))}",
        f"- Snapshots: main `{main_snap.sha256[:12]}…`, funds `{fund_snap.sha256[:12]}…`",
        f"- Settings taken from `{source['logreg']}` and `{source['xgb']}`; nothing was tuned here",
        f"- Chosen: **{best.name}**, calibration: {result.chosen}. Version `{saved.name}`",
        f"- Reliable: **{'yes' if v['reliable'] else 'no'}** (ECE ≤ 0.05: {v['ece_ok']}; beats "
        f"base rates: {v['beats_climatology']}; curves inside bootstrap bands: {v['curves_in_bands']}, "
        f"{len(result.bands['misses'])} of {result.bands['bins_checked']} checked bins outside)",
        "",
        "## Walk-forward cross-validation, fund rows only (mean of 4 folds, to 2020)",
        "",
        fmt(cv),
        "",
        "## Is the gain real? Log-loss gain over base rates per row, block-bootstrap 95% interval",
        "",
        fmt(gain),
        "",
        f"For the chosen model the interval {beats}. The gain is averaged over rows here, and the "
        "skill above over folds, so they differ slightly.",
        "",
        "## Skill per fold",
        "",
        fmt(per_fold),
        "",
        "## What the look-ahead error would have shown",
        "",
        "These markets close before New York, so SPY's value of the same date is the future. The "
        "join is wrong whether or not it helps; a small or negative difference means this model makes "
        "little use of SPY.",
        "",
        fmt(leaky),
        "",
        f"## Calibration holdout ({result.rows['holdout']['start']} to "
        f"{result.rows['holdout']['end']}, {result.rows['holdout']['rows']:,} fund rows)",
        "",
        fmt(hold),
        "",
        "## Usable rows per fund (test rows not counted)",
        "",
        fmt(counts),
        "",
    ]
    REPORT.write_text("\n".join(lines))
    print(f"saved {saved.name}; report: {REPORT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
