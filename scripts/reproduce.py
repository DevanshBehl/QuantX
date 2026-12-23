"""Reproduce a registered model from its data snapshot and config, and compare (objective O8).

    backend/.venv/bin/python scripts/reproduce.py                 # the active model
    backend/.venv/bin/python scripts/reproduce.py --version xgb-20261222-9807d7a-sigmoid

For a calibrated version it:
1. finds the snapshot whose hash the model recorded (refuses if the config's labels or splits
   no longer match what the model was trained with),
2. refits the uncalibrated base model on the same train + validation rows with the recorded
   parameters and seed (XGBoost single-threaded, decision D23),
3. recalibrates it on the calibration split exactly as ml/training/calibrate_models.py did,
4. checks that the base and calibrated probabilities are identical to the saved models' and that
   every stored calibration-holdout metric is reproduced.

Exit code 0 only if everything matches. Nothing is written; the test split is not read.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import get_config, get_settings  # noqa: E402
from app.core.logging import configure_logging  # noqa: E402
from app.data.loader import load_snapshot  # noqa: E402
from app.database.session import get_sessionmaker  # noqa: E402
from app.features.feature_pipeline import build_dataset  # noqa: E402
from app.features.splits import select  # noqa: E402
from app.prediction import registry  # noqa: E402
from app.prediction.calibration.abstention import history_counts  # noqa: E402
from app.prediction.calibration.calibrate import calibrate  # noqa: E402
from app.prediction.models import make_climatology, make_logreg  # noqa: E402
from app.prediction.training import fit_xgb, xy  # noqa: E402

TOLERANCE = 1e-12  # probabilities and metrics must match to floating-point noise


def snapshot_folder(sha: str) -> Path:
    root = get_settings().quantx_snapshot_dir
    for folder in sorted(p for p in root.iterdir() if (p / "manifest.json").exists()):
        if json.loads((folder / "manifest.json").read_text()).get("snapshot_sha256") == sha:
            return folder
    raise SystemExit(f"No snapshot with hash {sha[:12]}… under {root}.")


def max_diff(a: Any, b: Any) -> float:
    """Largest absolute difference between two (nested) numeric structures."""
    if isinstance(a, dict):
        return max((max_diff(a[k], b.get(k)) for k in a if k in b), default=0.0)
    if isinstance(a, list | tuple):
        return max((max_diff(x, y) for x, y in zip(a, b, strict=True)), default=0.0)
    if isinstance(a, int | float) and isinstance(b, int | float):
        if a != a and b != b:  # both NaN
            return 0.0
        return abs(float(a) - float(b))
    return 0.0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--version", help="registered calibrated version (default: the active one)")
    args = p.parse_args()
    configure_logging("WARNING")
    cfg = get_config()
    started = time.perf_counter()

    with get_sessionmaker()() as s:
        row = registry.get_version(s, args.version) if args.version else registry.active_version(s)
        if row is None:
            raise SystemExit("No active model; pass --version.")
        saved, meta = registry.load_model(row)
        base_saved, base_meta = registry.load_model(registry.get_version(s, meta["base_version"]))
    print(f"model {row.version} (base {meta['base_version']})")

    for key in ("labels", "splits"):
        now = getattr(cfg, key).model_dump(mode="json")
        if {k: now.get(k) for k in meta[key]} != meta[key]:
            raise SystemExit(f"config.{key} changed since training: {meta[key]} → {now}")
    folder = snapshot_folder(meta["data_snapshot_sha256"])
    ds = build_dataset(load_snapshot(folder), cfg)
    features = tuple(meta["feature_list"])
    print(f"snapshot {folder.name} ({ds.snapshot_sha256[:12]}…), {len(features)} features")

    # 2. the base model, refitted
    rows = pd.concat([select(ds.usable, "train"), select(ds.usable, "val")])
    rows = rows.sort_values(["date", "symbol"], kind="stable").reset_index(drop=True)
    x, y = xy(rows, features)
    seed, params = int(meta["seed"]), dict(meta["params"])
    if meta["model_type"] == "logreg":
        base = make_logreg(c=params["C"], seed=seed).fit(x, y)
    else:
        base, _ = fit_xgb(rows, features, seed, cfg.splits.embargo_days, params, n_jobs=1)
    checks: list[tuple[str, float]] = [
        (
            "base model probabilities (train + val rows)",
            float(np.abs(base.predict_proba(x) - base_saved.predict_proba(x)).max()),
        ),
    ]

    # 3. recalibrated exactly like ml/training/calibrate_models.py
    history = pd.Series(history_counts(ds.frame), index=ds.frame.index)
    calib_rows = select(ds.usable, "calib")
    calib = calib_rows.assign(history=history.loc[calib_rows.index]).reset_index(drop=True)
    clim = make_climatology().fit(x, y)
    r = calibrate(
        base,
        clim,
        calib,
        features,
        meta["model_type"],
        cfg.splits.embargo_days,
        seed=cfg.models.seed,
    )
    xc, _ = xy(calib, features)
    checks.append(
        (
            "calibrated probabilities (calibration rows)",
            float(np.abs(r.calibrated.predict_proba(xc) - saved.predict_proba(xc)).max()),
        )
    )
    checks.append(
        (
            "stored calibration-holdout metrics, every method",
            max_diff(meta["calibration_holdout_metrics"], r.holdout),
        )
    )
    same_choice = r.chosen == meta["calibration"]
    same_verdict = r.verdict["reliable"] == meta["reliability"]["reliable"]

    ok = same_choice and same_verdict and all(d <= TOLERANCE for _, d in checks)
    for name, d in checks:
        print(f"  {'PASS' if d <= TOLERANCE else 'FAIL'}  {name}: max difference {d:.2e}")
    print(
        f"  {'PASS' if same_choice else 'FAIL'}  calibration method: {r.chosen} "
        f"(recorded {meta['calibration']})"
    )
    print(
        f"  {'PASS' if same_verdict else 'FAIL'}  reliability verdict: "
        f"{r.verdict['reliable']} (recorded {meta['reliability']['reliable']})"
    )
    print(f"{'REPRODUCED' if ok else 'NOT REPRODUCED'} in {time.perf_counter() - started:.0f} s")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
