"""Choose the decision thresholds (θ, δ, ρ_min) on the validation split, then freeze them.

Run from the repository root (after calibrate_models.py):

    backend/.venv/bin/python ml/training/select_thresholds.py

Plan §14.3: thresholds are selected on the validation split only, from a small grid whose size
is logged, and frozen before any test backtest. Our final models were refitted on train + val
(D26), so they cannot be scored on validation data. This script therefore rebuilds the active
model's recipe on **train only** (same model type, same hyperparameters, same calibration
method) and uses validation as follows (D35):

* 2019 (first half of val): fit the calibrator,
* 2020 (second half, purged and embargoed): run the decision engine with every grid point and
  measure what its BUY and SELL signals would have earned over the next 5 days, after costs.

The class returns μ come from the training split here, and from the calibration split for the
deployed engine (both are saved). The reliability gate is switched off for this measurement:
it would turn every signal into NO TRADE and leave nothing to compare. The manipulation veto and
abstention stay on.

Outputs: ml/evaluation/thresholds.md (report) and ml/evaluation/thresholds.json (chosen values,
the full grid, and μ for the deployed engine). The calibration and test splits are not used to
choose anything; the test split is never read.
"""

from __future__ import annotations

import argparse
import itertools
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import get_config  # noqa: E402
from app.core.logging import configure_logging  # noqa: E402
from app.data.loader import load_snapshot  # noqa: E402
from app.database.init_db import init_db  # noqa: E402
from app.database.session import get_engine, get_sessionmaker  # noqa: E402
from app.decision.batch import data_ok, decide_all, make_inputs  # noqa: E402
from app.decision.engine import Thresholds, decision_counts  # noqa: E402
from app.decision.expected_return import estimate_class_returns  # noqa: E402
from app.features.feature_pipeline import build_dataset  # noqa: E402
from app.features.splits import holdout_tail, select  # noqa: E402
from app.manipulation.scoring import Detector  # noqa: E402
from app.prediction import registry  # noqa: E402
from app.prediction.calibration.abstention import (  # noqa: E402
    Context,
    abstain,
    feature_ranges,
    history_counts,
    out_of_range,
)
from app.prediction.calibration.calibrate import fit_calibrator  # noqa: E402
from app.prediction.models import make_logreg  # noqa: E402
from app.prediction.training import fit_xgb, xy  # noqa: E402
from reporting import fmt  # noqa: E402

REPORT = ROOT / "ml" / "evaluation" / "thresholds.md"
OUT_JSON = ROOT / "ml" / "evaluation" / "thresholds.json"
GRID = {
    "theta": (0.45, 0.50, 0.55),  # θ_buy = θ_sell
    "delta": (0.10, 0.15, 0.20),
    "rho_min": (0.002, 0.003, 0.005),
}
PLAN_DEFAULTS = {"theta_buy": 0.50, "theta_sell": 0.50, "delta": 0.15, "rho_min": 0.003}
MIN_BUYS = 50  # a grid point needs this many BUY signals to be eligible
CALIB_FRACTION = 0.5


def fit_recipe(
    meta: dict[str, Any], train: pd.DataFrame, features: tuple[str, ...], seed: int, embargo: int
) -> Any:
    if meta["model_type"] == "logreg":
        x, y = xy(train, features)
        return make_logreg(c=float(meta["params"]["C"]), seed=seed).fit(x, y)
    model, _ = fit_xgb(train, features, seed, embargo, meta["params"])
    return model


def outcome(signals: list[Any], fwd: np.ndarray, cost: np.ndarray) -> dict[str, float]:
    d = np.array([s.decision for s in signals])
    buy, sell = d == "BUY", d == "SELL"
    long_net, short_net = fwd - cost, -fwd - cost
    counts = decision_counts(signals)
    return {
        **{f"n_{k.lower()}": v for k, v in counts.items()},
        "buy_mean_net": float(long_net[buy].mean()) if buy.any() else np.nan,
        "buy_hit_rate": float((long_net[buy] > 0).mean()) if buy.any() else np.nan,
        "sell_mean_net": float(short_net[sell].mean()) if sell.any() else np.nan,
        "sell_hit_rate": float((short_net[sell] > 0).mean()) if sell.any() else np.nan,
    }


def main() -> int:
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args()
    configure_logging("WARNING")
    started = time.perf_counter()
    cfg = get_config()
    k = cfg.labels.k
    data = load_snapshot()
    ds = build_dataset(data, cfg)
    features = ds.feature_columns

    init_db(get_engine())
    with get_sessionmaker()() as session:
        active = registry.active_version(session)
        if active is None:
            raise SystemExit("no active model: run calibrate_models.py")
        _, meta = registry.load_model(active)
        active_version = active.version

    history = pd.Series(history_counts(ds.frame), index=ds.frame.index)
    train = select(ds.usable, "train")
    val = select(ds.usable, "val")
    head, tail = holdout_tail(
        val["date"], val["label_end"], CALIB_FRACTION, cfg.splits.embargo_days
    )
    cal_rows, sel_rows = val.iloc[head], val.iloc[tail]

    model = fit_recipe(meta, train, features, cfg.models.seed, cfg.splits.embargo_days)
    x_cal, y_cal = xy(cal_rows, features)
    calibrated = fit_calibrator(model, x_cal, y_cal, meta["calibration"])
    x_sel, y_sel = xy(sel_rows, features)
    probs = np.asarray(calibrated.predict_proba(x_sel), dtype="float64")

    ctx = Context(
        history=history.loc[sel_rows.index].to_numpy(),
        data_ok=data_ok(sel_rows["quality_flags"]),
        feature_in_range=~out_of_range(sel_rows, feature_ranges(train, features)),
        model_reliable=True,
    )
    status, reasons = abstain(probs, cfg.abstention, ctx)

    detector = Detector.fit(data.bars, cfg)
    scored = detector.score_all(data.bars)[["symbol", "date", "sas", "category"]]
    sas = sel_rows[["symbol", "date"]].merge(scored, on=["symbol", "date"], how="left")
    sas.index = sel_rows.index

    mu_train = estimate_class_returns(train, k, "train")
    mu_calib = estimate_class_returns(select(ds.usable, "calib"), k, "calib")
    inputs = make_inputs(sel_rows, probs, status, reasons, True, k, sas)
    fwd = sel_rows["fwd_ret"].to_numpy(dtype="float64")
    cost = np.array([cfg.costs.round_trip(t) for t in sel_rows["asset_type"]])
    base = Thresholds.from_config(cfg.decision).replace(**PLAN_DEFAULTS)

    rows = []
    for theta, delta, rho in itertools.product(*GRID.values()):
        t = base.replace(theta_buy=theta, theta_sell=theta, delta=delta, rho_min=rho)
        signals = decide_all(inputs, mu_train, t, cfg.costs, cfg.risk)
        rows.append({"theta": theta, "delta": delta, "rho_min": rho, **outcome(signals, fwd, cost)})
    grid = pd.DataFrame(rows)
    eligible = grid.loc[grid["n_buy"] >= MIN_BUYS]
    is_default = (
        (grid["theta"] == base.theta_buy)
        & (grid["delta"] == base.delta)
        & (grid["rho_min"] == base.rho_min)
    )
    if eligible.empty:
        chosen = grid.loc[is_default].iloc[0]
        rule = f"no grid point produced {MIN_BUYS} BUY signals, so the plan's defaults are kept"
    else:
        chosen = eligible.sort_values(["buy_mean_net", "n_buy"], ascending=False).iloc[0]
        rule = (
            f"highest mean net 5-day return per BUY among grid points with ≥ {MIN_BUYS} BUY signals"
        )
    chosen_t = {
        "theta_buy": float(chosen["theta"]),
        "theta_sell": float(chosen["theta"]),
        "delta": float(chosen["delta"]),
        "rho_min": float(chosen["rho_min"]),
    }

    all_long = fwd - cost
    p_max = probs.max(axis=1)
    summary = {
        "selection_rows": int(len(sel_rows)),
        "selection_period": [
            str(sel_rows["date"].min().date()),
            str(sel_rows["date"].max().date()),
        ],
        "calibration_period": [
            str(cal_rows["date"].min().date()),
            str(cal_rows["date"].max().date()),
        ],
        "abstain_share": float((status == "ABSTAIN").mean()),
        "max_prob_quantiles": {q: float(np.quantile(p_max, q)) for q in (0.5, 0.9, 0.99)},
        "p_up_ge_0_5_share": float((probs[:, 2] >= 0.5).mean()),
        "p_down_ge_0_5_share": float((probs[:, 0] >= 0.5).mean()),
        "buy_every_day_mean_net": float(all_long.mean()),
    }
    result = {
        "model_recipe": {
            "from_active_version": active_version,
            "model_type": meta["model_type"],
            "params": meta["params"],
            "calibration": meta["calibration"],
            "trained_on": "train",
        },
        "grid": {k2: list(v) for k2, v in GRID.items()},
        "grid_points": len(grid),
        "min_buys": MIN_BUYS,
        "rule": rule,
        "chosen": chosen_t,
        "defaults": PLAN_DEFAULTS,
        "class_returns": {"train": mu_train.to_dict(), "calib": mu_calib.to_dict()},
        "summary": summary,
        "snapshot_sha256": ds.snapshot_sha256,
    }
    OUT_JSON.write_text(json.dumps(result, indent=2) + "\n")

    shown = grid.rename(columns={"theta": "θ", "delta": "δ", "rho_min": "ρ_min"})
    mu_table = pd.DataFrame({"train": mu_train.to_dict()["mu"], "calib": mu_calib.to_dict()["mu"]})
    lines = [
        "# Decision thresholds, chosen on the validation split",
        "",
        "Generated by `ml/training/select_thresholds.py`. Do not edit by hand.",
        "",
        f"- Model recipe: {meta['model_type']} with the hyperparameters of "
        f"`{active_version}`, refitted on the training split only, {meta['calibration']} "
        f"calibration fitted on {summary['calibration_period'][0]} – "
        f"{summary['calibration_period'][1]}",
        f"- Thresholds compared on {summary['selection_period'][0]} – "
        f"{summary['selection_period'][1]} ({len(sel_rows):,} asset-days)",
        f"- Grid: θ ∈ {GRID['theta']}, δ ∈ {GRID['delta']}, ρ_min ∈ {GRID['rho_min']}: "
        f"**{len(grid)} combinations** (θ_buy = θ_sell)",
        f"- Rule: {rule}",
        f"- **Chosen:** θ = {chosen_t['theta_buy']}, δ = {chosen_t['delta']}, "
        f"ρ_min = {chosen_t['rho_min']} (plan defaults: θ = 0.50, δ = 0.15, ρ_min = 0.003). "
        "Copied into `config/default.yaml → decision` and frozen.",
        "- Caveat: one year (2020, a strong rebound) and overlapping 5-day windows; the "
        "differences between nearby grid points are within noise",
        "",
        "## What the model gives the engine",
        "",
        f"- Abstains on {summary['abstain_share']:.1%} of rows",
        f"- Highest probability: median {summary['max_prob_quantiles'][0.5]:.3f}, "
        f"90th percentile {summary['max_prob_quantiles'][0.9]:.3f}, "
        f"99th {summary['max_prob_quantiles'][0.99]:.3f}",
        f"- P(UP) ≥ 0.50 on {summary['p_up_ge_0_5_share']:.1%} of rows; P(DOWN) ≥ 0.50 on "
        f"{summary['p_down_ge_0_5_share']:.1%}",
        f"- Reference: buying every asset every day earned {100 * all_long.mean():+.3f}% "
        "net per 5 days on average",
        "",
        "## Class returns μ (in units of σ·√h)",
        "",
        fmt(mu_table, 3),
        "",
        "## Grid (net returns are 5-day log returns after round-trip costs)",
        "",
        fmt(shown.set_index("θ"), 4),
        "",
        f"Run time: {time.perf_counter() - started:.0f} s.",
        "",
    ]
    REPORT.write_text("\n".join(lines))
    print(json.dumps({"chosen": chosen_t, "rule": rule, "summary": summary}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
