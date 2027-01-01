"""Fit and judge the volatility forecast for all assets and funds.

    backend/.venv/bin/python ml/experiments/volatility.py
    backend/.venv/bin/python ml/experiments/volatility.py --no-save   # print only

The protocol is in app/prediction/volatility.py. Writes ml/evaluation/volatility.md and one folder
under ml/artifacts/volatility/. The locked test split is not read.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "ml" / "training"))

from app.core.config import get_config, get_settings  # noqa: E402
from app.data.loader import load_snapshot  # noqa: E402
from app.data.snapshot import latest_snapshot  # noqa: E402
from app.features.splits import select, walk_forward_folds  # noqa: E402
from app.prediction import volatility as vol  # noqa: E402
from app.prediction.global_funds import FOLDER as FUNDS  # noqa: E402
from app.prediction.global_funds import block_bootstrap, merge  # noqa: E402
from app.prediction.tuning import N_FOLDS  # noqa: E402
from reporting import fmt  # noqa: E402

REPORT = ROOT / "ml" / "evaluation" / "volatility.md"


def by_group(loss: pd.DataFrame) -> pd.DataFrame:
    return loss.drop(columns=["date", "fold"], errors="ignore").groupby("group").mean()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-save", action="store_true", help="print results only")
    args = parser.parse_args()
    cfg, settings = get_config(), get_settings()
    folder = latest_snapshot(settings.quantx_snapshot_dir / FUNDS)
    if folder is None:
        raise SystemExit("no funds snapshot: run scripts/ingest.py --funds first")
    data = merge(load_snapshot(), load_snapshot(folder))
    frame = vol.build(data, cfg.benchmark)
    embargo, simple = cfg.splits.embargo_days, list(vol.SIMPLE)

    dev, later, cv, folds_won = {}, {}, {}, {}
    for h in vol.HORIZONS:
        rows = vol.labelled(frame, h, cfg.splits)
        dev[h] = pd.concat([select(rows, "train"), select(rows, "val")]).sort_values(
            ["date", "symbol"], kind="stable"
        )
        later[h] = select(rows, "calib")
        parts = []
        folds = walk_forward_folds(dev[h]["date"], dev[h][f"end_{h}"], N_FOLDS, embargo)
        for i, (tr, va) in enumerate(folds, 1):
            fitted = {n: vol.fit(dev[h].iloc[tr], c, h) for n, c in vol.CANDIDATES.items()}
            parts.append(vol.losses(dev[h].iloc[va], h, fitted).assign(fold=i))
        cv[h] = pd.concat(parts, ignore_index=True)
    score = {n: float(np.mean([cv[h][n].mean() for h in vol.HORIZONS])) for n in vol.CANDIDATES}
    best = min(score, key=lambda n: score[n])

    simple_score = {n: float(np.mean([cv[h][n].mean() for h in vol.HORIZONS])) for n in simple}
    fallback = min(simple_score, key=lambda n: simple_score[n])

    horizons: dict[str, Any] = {}
    verdicts, tables = [], {}
    for h in vol.HORIZONS:
        f = vol.fit(dev[h], vol.CANDIDATES[best], h)
        plain = vol.simple_formula(fallback)
        q = {m: vol.move_quantiles(dev[h], x, h) for m, x in (("formula", f), ("simple", plain))}
        loss = vol.losses(later[h], h, {best: f})
        tables[h] = (by_group(cv[h]), by_group(loss))
        per_fold = cv[h].drop(columns=["date", "group"]).groupby("fold").mean()
        folds_won[h] = int((per_fold[best] < per_fold[simple].min(axis=1)).sum())
        groups = {}
        for g in vol.GROUPS:
            c, lt = tables[h][0].loc[g], tables[h][1].loc[g]
            rival_cv, rival = str(c[simple].idxmin()), str(lt[simple].idxmin())
            part = loss.loc[loss["group"] == g]
            gain = part.assign(gain=part[rival] - part[best])
            lo, hi = block_bootstrap(gain)
            sub = later[h].loc[later[h]["group"] == g]
            entry = {
                "better": bool(c[best] < c[rival_cv] and lt[best] < lt[rival] and lo > 0),
                "best_simple": rival,
                "cv_improvement": float(1 - c[best] / c[rival_cv]),
                "improvement": float(1 - lt[best] / lt[rival]),
                "gain_interval": [lo, hi],
                "range_coverage": {
                    "formula": vol.coverage(sub, f, h, q["formula"]),
                    "simple": vol.coverage(sub, plain, h, q["simple"]),
                },
                "rows": len(sub),
            }
            groups[g] = entry
            shown = "formula" if entry["better"] else "simple"
            verdicts.append(
                {
                    "Group": g,
                    "Sessions": h,
                    "Better, folds to 2020": f"{entry['cv_improvement']:+.1%}",
                    "Better, later data": f"{entry['improvement']:+.1%}",
                    "95% interval of the gain": f"{lo:+.3f} to {hi:+.3f}",
                    "Best simple guess": rival,
                    "Passed": "yes" if entry["better"] else "no",
                    "Shown in the app": "formula" if entry["better"] else fallback,
                    "Its 80% range held": f"{entry['range_coverage'][shown]:.0%}",
                }
            )
        horizons[str(h)] = {
            **{
                m: {
                    "features": list(x.features),
                    "weights": list(x.weights),
                    "intercept": x.intercept,
                    "move_quantiles": list(q[m]),
                }
                for m, x in (("formula", f), ("simple", plain))
            },
            "groups": groups,
        }
    verdict = pd.DataFrame(verdicts).set_index("Group")
    span = [str(later[5]["date"].agg(k).date()) for k in ("min", "max")]
    print({n: round(s, 4) for n, s in score.items()}, "| best:", best, "| later:", span)
    print("folds won:", folds_won)
    print(verdict.to_string())
    for h in vol.HORIZONS:
        for t in tables[h]:
            print(t.T.round(4).to_string(), "\n")
    if args.no_save:
        return 0

    saved = vol.save(
        settings.quantx_artifact_dir,
        {
            "experiment": "volatility",
            "candidate": best,
            "candidate_scores": score,
            "fallback": fallback,
            "range_share": vol.RANGE_SHARE,
            "horizons": horizons,
            "checked_on": span,
            "data_snapshot_sha256": data.sha256,
            "splits": cfg.splits.model_dump(mode="json"),
            "benchmark": cfg.benchmark,
        },
    )
    lines = [
        "# Experiment: volatility forecast",
        "",
        "Generated by `ml/experiments/volatility.py`. Do not edit by hand.",
        "",
        "How much prices will move over the next 5 and 20 sessions, not which way. Separate from the "
        "direction model and not used by signals, sizes or backtests. The locked test split was not read.",
        "",
        f"- Assets: {len(data.bars)}. Data: `{data.sha256[:12]}…`. Version `{saved.name}`",
        f"- Chosen: **{best}**, out of {len(score)} formulas",
        f"- Later data: {span[0]} to {span[1]}, not used for fitting or choosing",
        "",
        "## Verdict",
        "",
        "Each group must beat every simple guess twice, with an interval above zero. The percentages "
        "compare forecast error (QLIKE) with the best simple guess of that period, picked afterwards.",
        "",
        fmt(verdict),
        "",
        "Where the formula did not pass, the app shows the simple guess with the best score in the "
        f"folds ({fallback}) and says so.",
        "",
        "Folds won against every simple guess: "
        + ", ".join(f"{folds_won[h]} of {N_FOLDS} ({h} sessions)" for h in vol.HORIZONS)
        + ".",
        "",
        "## Choosing the formula (mean QLIKE over both horizons, lower is better)",
        "",
        fmt(pd.DataFrame({"QLIKE": score})),
    ]
    for h in vol.HORIZONS:
        for title, t in zip(("folds to 2020", "later data"), tables[h], strict=True):
            lines += ["", f"## QLIKE, next {h} sessions, {title}", "", fmt(t.T)]
    REPORT.write_text("\n".join(lines) + "\n")
    print(f"saved {saved.name}; report: {REPORT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
