"""The final evaluation on the locked test split (plan §11.2 step 10). Run once, in Week 13.

    backend/.venv/bin/python ml/evaluation/evaluate_final.py            # dry run: what is frozen
    backend/.venv/bin/python ml/evaluation/evaluate_final.py --confirm  # the one evaluation

Without --confirm nothing touches the test split: the script prints the pre-registration (every
model, threshold and setting that will be evaluated) and stops. With --confirm it writes that
record and a lock to ml/evaluation/final/, then reads the test split once and writes
ml/evaluation/final/final_evaluation.md (+ results.json). A second run is refused; pass
--acknowledge-rerun only to repeat it on purpose, which the lock file then records.

What is evaluated (all frozen before the unlock):
* every calibrated model in the registry, on the test rows, against climatology fitted on the
  train and validation labels (objective O3);
* the walk-forward forecasts for the test period;
* backtests over the test period (as designed and with the reliability gate off) against
  equal-weight buy-and-hold and SPY, with the Sharpe interval, deflated Sharpe, cost
  sensitivity and the random-signal baseline; and the whole out-of-sample span split by period;
* the anomaly detector's alert rate on the test period against the development period.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "ml" / "training"))
sys.path.insert(0, str(ROOT / "ml" / "evaluation"))

from app.backtesting.engine import Settings  # noqa: E402
from app.core.config import get_config, get_settings  # noqa: E402
from app.core.logging import configure_logging  # noqa: E402
from app.data.loader import load_snapshot  # noqa: E402
from app.database.session import get_sessionmaker  # noqa: E402
from app.decision.engine import Thresholds  # noqa: E402
from app.evaluation.final import (  # noqa: E402
    AlreadyEvaluated,
    FrozenModel,
    climatology_probs,
    detector_section,
    locked_test_rows,
    model_section,
    objectives,
    read_lock,
    unlock,
    walk_forward_section,
)
from app.features.feature_pipeline import build_dataset  # noqa: E402
from app.manipulation.scoring import DETECTOR_VERSION, Detector  # noqa: E402
from app.prediction import registry  # noqa: E402
from app.prediction.artifacts import git_commit  # noqa: E402
from app.prediction.wf_store import load_run  # noqa: E402
from app.services.backtest_service import CONFIGS_TRIED, Spec, run_backtest  # noqa: E402
from backtest_report import table  # noqa: E402
from reporting import fmt  # noqa: E402

OUT = ROOT / "ml" / "evaluation" / "final"


def frozen_models() -> list[dict[str, Any]]:
    with get_sessionmaker()() as s:
        rows = [v for v in registry.list_versions(s) if v.calibration_method not in (None, "none")]
        return [
            {
                "version": v.version,
                "model_type": v.model_type,
                "calibration": v.calibration_method,
                "is_reliable": v.is_reliable,
                "is_active": v.is_active,
                "artifact_path": v.artifact_path,
            }
            for v in rows
        ]


def preregistration(cfg: Any, wf_meta: dict[str, Any]) -> dict[str, Any]:
    return {
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "models": frozen_models(),
        "climatology": "class base rates of the train + validation labels (Laplace alpha = 1)",
        "walk_forward_run": wf_meta.get("run"),
        "walk_forward_recipe": wf_meta.get("recipe"),
        "data_snapshot_sha256": wf_meta.get("data_snapshot_sha256"),
        "splits": cfg.splits.model_dump(mode="json"),
        "labels": cfg.labels.model_dump(mode="json"),
        "decision_thresholds": cfg.decision.model_dump(mode="json"),
        "abstention": cfg.abstention.model_dump(mode="json"),
        "costs": cfg.costs.model_dump(mode="json"),
        "risk": cfg.risk.model_dump(mode="json"),
        "detector_version": DETECTOR_VERSION,
        "deflated_sharpe_trials": CONFIGS_TRIED,
        "backtests": [
            "test period, gate on",
            "test period, gate off",
            "full out-of-sample span by period, gate off",
        ],
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--confirm", action="store_true", help="unlock and evaluate the test split")
    p.add_argument(
        "--acknowledge-rerun",
        action="store_true",
        help="evaluate again although the lock says it was done (recorded)",
    )
    p.add_argument("--seeds", type=int, default=100, help="random-baseline seeds")
    args = p.parse_args()
    configure_logging("WARNING")
    cfg = get_config()
    preds, wf_meta = load_run(root=get_settings().quantx_artifact_dir)
    record = preregistration(cfg, wf_meta)

    lock = read_lock(OUT)
    if not args.confirm:
        print(json.dumps(record, indent=2, default=str))
        print(
            "\nDry run: nothing was read from the test split."
            + (
                f" (Already evaluated at {lock['unlocked_at']}.)"
                if lock
                else " Re-run with --confirm to evaluate it, once."
            )
        )
        return 0
    try:
        lock = unlock(OUT, record, acknowledge_rerun=args.acknowledge_rerun)
    except AlreadyEvaluated as exc:
        print(exc)
        return 1
    started = time.perf_counter()

    # ---- models on the test rows
    data = load_snapshot()
    ds = build_dataset(data, cfg)
    test = locked_test_rows(ds.usable)
    models = []
    with get_sessionmaker()() as s:
        for m in record["models"]:
            est, meta = registry.load_model(registry.get_version(s, m["version"]))
            models.append(
                FrozenModel(
                    m["version"], m["model_type"], m["calibration"], m["is_reliable"], est, meta
                )
            )
    section = model_section(ds.usable, test, ds.feature_columns, models, cfg)
    obj = objectives(section)
    with get_sessionmaker()() as s:
        for version, res in section["models"].items():
            registry.record_metrics(
                s,
                version,
                "test",
                res["metrics"],
                {"evaluated_at": lock["runs"][-1], "rows": section["rows"]},
            )
        s.commit()

    # ---- walk-forward forecasts on the same rows
    clim = climatology_probs(ds.usable, ds.feature_columns, 1)
    wf = walk_forward_section(preds, test, clim)

    # ---- backtests
    types = {sym: data.asset_type(sym) for sym in data.bars}
    sas = Detector.fit(data.bars, cfg).score_all(data.bars)
    thresholds = Thresholds.from_config(cfg.decision)
    settings = Settings.from_config(cfg)
    symbols = sorted(data.bars)
    t0, t1 = pd.Timestamp(test["date"].min()), pd.Timestamp(preds["date"].max())
    runs: dict[str, Any] = {}
    for name, gate in (("as designed", True), ("research: gate off", False)):
        spec = Spec(
            symbols, t0.date(), t1.date(), settings, thresholds, gate, name, random_seeds=args.seeds
        )
        runs[name] = run_backtest(data.bars, types, preds, wf_meta, sas, spec, cfg)
    spy = run_backtest(
        {"SPY": data.bars["SPY"]},
        types,
        preds,
        wf_meta,
        sas,
        Spec(
            ["SPY"],
            t0.date(),
            t1.date(),
            settings,
            thresholds,
            False,
            random_seeds=0,
            cost_levels=(),
        ),
        cfg,
        extras=False,
    )
    full = run_backtest(
        data.bars,
        types,
        preds,
        wf_meta,
        sas,
        Spec(
            symbols,
            pd.Timestamp(preds["date"].min()).date(),
            t1.date(),
            settings,
            thresholds,
            False,
            "full span",
            random_seeds=0,
        ),
        cfg,
    )

    # ---- detector
    detector = detector_section(sas, list(cfg.detector.categories), t0)

    results = {
        "lock": lock,
        "preregistration": record,
        "models": section,
        "objective_o3": obj,
        "walk_forward": wf,
        "detector": detector,
        "backtests": {
            k: {
                "metrics": o.metrics,
                "signal_counts": o.signal_counts,
                "stats": o.stats,
                "benchmark": o.benchmark_metrics,
            }
            for k, o in runs.items()
        },
        "spy": spy.benchmark_metrics,
        "full_span_periods": full.stats.get("periods", []),
        "run_seconds": round(time.perf_counter() - started),
    }
    (OUT / "results.json").write_text(json.dumps(results, indent=2, default=str) + "\n")
    (OUT / "final_evaluation.md").write_text(report(results))
    print(report(results))
    return 0


def report(r: dict[str, Any]) -> str:
    m = r["models"]
    rows = {"climatology": m["climatology"], **{k: v["metrics"] for k, v in m["models"].items()}}
    keys = [
        "log_loss",
        "log_loss_skill",
        "brier",
        "brier_skill",
        "ece",
        "accuracy",
        "balanced_accuracy",
        "macro_f1",
        "roc_auc_ovr",
    ]
    metrics = pd.DataFrame({k: {n: v.get(n) for n in keys} for k, v in rows.items()})
    verdicts = pd.DataFrame(
        {
            k: {
                **v["verdict_on_test"],
                "abstains (all reasons)": v["abstention"]["abstain_share"],
                "kept by probability rules": v["abstention"]["kept_by_probability_rules"],
                "accuracy when kept": v["abstention"]["accuracy_when_kept"],
            }
            for k, v in m["models"].items()
        }
    )
    o = r["objective_o3"]
    bt = r["backtests"]
    research = bt["research: gate off"]
    st = research["stats"]
    lines = [
        "# Final evaluation on the locked test split",
        "",
        "Generated by `ml/evaluation/evaluate_final.py`. Do not edit by hand. "
        f"Test split unlocked at {r['lock']['unlocked_at']} "
        f"(commit {r['lock'].get('git_commit')}); "
        f"reruns acknowledged: {r['lock']['reruns_acknowledged']}. Everything evaluated here was "
        "frozen beforehand in `preregistration.json`.",
        "",
        f"- Test rows: {m['rows']:,} asset-days, {m['assets']} assets, {m['start']} – {m['end']} "
        "(labelled rows only; the last few days have no 5-day outcome yet)",
        f"- Run time: {r['run_seconds']} s",
        "",
        "## Probability quality on the test split",
        "",
        fmt(metrics, 4),
        "",
        "Skill scores are relative to climatology (the train + validation base rates).",
        "",
        "## Reliability rule and abstention on the test split",
        "",
        fmt(verdicts, 3),
        "",
        "## Objective O3",
        "",
        f"XGBoost log loss below climatology: **{o.get('xgb_beats_climatology')}**; below "
        f"logistic regression: **{o.get('xgb_beats_logreg')}**; calibrated ECE ≤ {o['max_ece']}: "
        f"**{o.get('xgb_ece_ok')}**. Objective met: **{o.get('met')}**.",
        "",
        "## Walk-forward forecasts on the test period",
        "",
        (
            fmt(pd.DataFrame(r["walk_forward"]["folds"]).T, 4)
            if r["walk_forward"].get("folds")
            else "No walk-forward forecasts cover the test rows."
        ),
        "",
        "## Backtests on the test period",
        "",
        table(
            {
                **{k: v["metrics"] for k, v in bt.items()},
                "Buy & hold (equal weight)": research["benchmark"],
                "Buy & hold SPY": r["spy"],
            }
        ),
        "",
    ]
    if research["metrics"].get("n_trades"):
        rb = st.get("random_baseline", {})
        lines += [
            f"Research variant: Sharpe 95% CI [{st['sharpe_ci95'][0]:.2f}, "
            f"{st['sharpe_ci95'][1]:.2f}], "
            f"Lo standard error {st['sharpe_se_lo2002']:.2f}, deflated Sharpe "
            f"{st['deflated_sharpe']:.3f} ({st['n_trials']} configurations)."
            + (
                f" It beats {rb['total_return']['strategy_percentile']:.0%} of {rb['seeds']} "
                "random "
                "signal sets with the same number of BUYs."
                if rb
                else ""
            ),
            "",
            "### Cost sensitivity (research variant)",
            "",
            fmt(pd.DataFrame(st["cost_sensitivity"]).set_index("bps_per_side"), 4),
            "",
        ]
    lines += [
        "## The whole out-of-sample span, by period (research variant)",
        "",
        fmt(pd.DataFrame(r["full_span_periods"]).set_index("period"), 4)
        if r["full_span_periods"]
        else "No periods.",
        "",
        "## Anomaly detector: alert rates, development vs test",
        "",
        fmt(pd.DataFrame(r["detector"]).T, 4),
        "",
        "There are no labels for real manipulation, so this checks that the alert rate is stable,"
        " not that the alerts are right.",
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
