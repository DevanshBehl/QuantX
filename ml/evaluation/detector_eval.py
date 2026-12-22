"""Evaluate the anomaly detector on injected pump-and-dump events and on real data (plan §12.4).

Run from the repository root:

    backend/.venv/bin/python ml/evaluation/detector_eval.py
    backend/.venv/bin/python ml/evaluation/detector_eval.py --per-asset 2   # quicker

What is measured:

* **Recall**: share of injected events with at least one day at or above the threshold between
  the event's first day and 5 bars after it ends.
* **Detection delay**: bars from the first pump day to the first day ≥ MODERATE (40).
* **False alerts per asset-year**: alert *episodes* (days ≥ threshold, merged across gaps of
  ≤ 5 bars) on the real, untouched series, divided by the years of data. Real data contains
  genuine events (meme rallies, crashes), so this counts every alert that is not an injected
  pump-and-dump: it is an upper bound on false alarms, and the plan's target is ≤ 1.
* **Precision** inside the synthetic series: episodes that overlap the injected event, over all
  episodes in those series.
* **Ablation**: the same measurements for each layer alone (z-scores, rules, Isolation Forest)
  and for the combined score.
* **Weight check**: recall and false alerts for alternative layer weights (decision D21).

The detector is fitted on real data only (Layer 1 reference up to 2018, Isolation Forests on
trailing real years); synthetic series are only scored. Everything synthetic is labelled
`synthetic` and kept out of the database.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "ml" / "training"))

from app.core.config import get_config  # noqa: E402
from app.data.loader import load_snapshot  # noqa: E402
from app.manipulation.scoring import Detector, combine, episodes  # noqa: E402
from app.manipulation.synthetic import make_events  # noqa: E402
from reporting import fmt  # noqa: E402

REPORT = ROOT / "ml" / "evaluation" / "detector_eval.md"
EVENTS_CSV = ROOT / "ml" / "evaluation" / "detector_events.csv"
THRESHOLDS = (40, 65, 85)
AFTER = 5  # bars after the event still counted as detecting it
WEIGHT_SETS = {
    "default (0.35 / 0.35 / 0.30)": (0.35, 0.35, 0.30),
    "equal (⅓ each)": (1 / 3, 1 / 3, 1 / 3),
    "z-heavy (0.50 / 0.25 / 0.25)": (0.50, 0.25, 0.25),
    "rules-heavy (0.25 / 0.50 / 0.25)": (0.25, 0.50, 0.25),
    "forest-heavy (0.25 / 0.25 / 0.50)": (0.25, 0.25, 0.50),
    "no forest (0.50 / 0.50 / 0)": (0.50, 0.50, 0.0),
}


def scores(table: pd.DataFrame, weights: tuple[float, float, float]) -> dict[str, pd.Series]:
    """Combined score with `weights`, plus each layer alone on the same 0–100 scale."""
    return {
        "combined": combine(table["t_z"], table["s_r"], table["t_if"], weights),
        "z-scores only": 100 * table["t_z"],
        "rules only": 100 * table["s_r"],
        "forest only": 100 * table["t_if"],
    }


def asset_years(table: pd.DataFrame) -> float:
    span = table.groupby("symbol")["date"].agg(lambda d: (d.max() - d.min()).days / 365.25)
    return float(span.sum())


def windows(syn: pd.DataFrame, events: pd.DataFrame) -> list[np.ndarray]:
    """Row positions in `syn` of each event's detection window (event days + AFTER bars)."""
    first = syn.groupby("symbol", sort=False).indices
    out = []
    for e in events.itertuples():
        rows = first[e.symbol]
        out.append(rows[e.start : e.start + e.pump_days + e.dump_days + AFTER])
    return out


def event_hits(win: list[np.ndarray], score: pd.Series, threshold: float) -> pd.DataFrame:
    """Per event: detected or not, and the delay to the first day ≥ threshold."""
    values = score.to_numpy()
    out = []
    for rows in win:
        above = np.flatnonzero(values[rows] >= threshold)
        out.append({"detected": bool(len(above)), "delay": above[0] if len(above) else np.nan})
    return pd.DataFrame(out)


def precision(
    syn: pd.DataFrame,
    events: pd.DataFrame,
    win: list[np.ndarray],
    score: pd.Series,
    threshold: float,
) -> float:
    """Episodes in the synthetic series that overlap their injected event, over all episodes."""
    eps = episodes(syn.assign(_s=score.to_numpy()), threshold, score="_s")
    if eps.empty:
        return float("nan")
    dates = syn["date"].to_numpy()
    span = {
        e.symbol: (dates[w[0]], dates[w[-1]]) for e, w in zip(events.itertuples(), win, strict=True)
    }
    hit = sum(
        int(e.start <= span[e.symbol][1] and e.end >= span[e.symbol][0]) for e in eps.itertuples()
    )
    return hit / len(eps)


def evaluate(
    real: pd.DataFrame,
    syn: pd.DataFrame,
    events: pd.DataFrame,
    weights: tuple[float, float, float],
    years: float,
) -> pd.DataFrame:
    rows = []
    win = windows(syn, events)
    real_scores, syn_scores = scores(real, weights), scores(syn, weights)
    for name in real_scores:
        for t in THRESHOLDS:
            hits = event_hits(win, syn_scores[name], t)
            false = len(episodes(real.assign(_s=real_scores[name].to_numpy()), t, score="_s"))
            rows.append(
                {
                    "layers": name,
                    "threshold": t,
                    "recall": hits["detected"].mean(),
                    "median delay (bars)": hits["delay"].median(),
                    "precision (synthetic series)": precision(
                        syn, events, win, syn_scores[name], t
                    ),
                    "alerts per asset-year (real)": false / years,
                }
            )
    return pd.DataFrame(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--per-asset", type=int, default=5, help="injected events per asset")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    started = time.perf_counter()

    cfg = get_config()
    data = load_snapshot()
    detector = Detector.fit(data.bars, cfg)
    real = detector.score_all(data.bars)
    years = asset_years(real)
    series, events = make_events(data.bars, per_asset=args.per_asset, seed=args.seed)
    syn = detector.score_all(series)

    w = cfg.detector.weights
    main_table = evaluate(real, syn, events, (w.z, w.rules, w.iforest), years)
    print(main_table.round(3).to_string(index=False))

    win = windows(syn, events)
    weight_rows: list[dict[str, Any]] = []
    for name, ws in WEIGHT_SETS.items():
        combined = scores(real, ws)["combined"]
        syn_combined = scores(syn, ws)["combined"]
        for t in (40, 65):
            weight_rows.append(
                {
                    "weights (z / rules / forest)": name,
                    "threshold": t,
                    "recall": event_hits(win, syn_combined, t)["detected"].mean(),
                    "alerts per asset-year (real)": len(
                        episodes(real.assign(_s=combined.to_numpy()), t, score="_s")
                    )
                    / years,
                }
            )
    weights = pd.DataFrame(weight_rows)

    combined = scores(syn, (w.z, w.rules, w.iforest))["combined"]
    detail = events.copy()
    for t in THRESHOLDS:
        h = event_hits(win, combined, t)
        detail[f"detected_{t}"] = h["detected"].to_numpy()
    detail["delay_40"] = event_hits(win, combined, 40)["delay"].to_numpy()
    detail.to_csv(EVENTS_CSV, index=False)

    def recall_by(col: str, bins: list[float]) -> pd.DataFrame:
        cut = pd.cut(detail[col], bins)
        return detail.groupby(cut, observed=True)[[f"detected_{t}" for t in THRESHOLDS]].mean()

    real_cat = (
        real["category"]
        .value_counts(normalize=True)
        .reindex(["LOW", "MODERATE", "HIGH", "CRITICAL"])
        .fillna(0)
    )
    top = episodes(real, 85).sort_values("peak", ascending=False)
    lines = [
        "# Anomaly detector evaluation",
        "",
        "Generated by `ml/evaluation/detector_eval.py`. Do not edit by hand.",
        "",
        f"- Snapshot: `{data.sha256[:12]}…`; real data: {len(data.bars)} assets, "
        f"{years:,.0f} asset-years",
        f"- Injected events: {len(events)} ({args.per_asset} per asset, seed {args.seed}); "
        "label_source = synthetic",
        f"- Run time: {time.perf_counter() - started:.0f} s",
        "",
        "## Main results",
        "",
        fmt(main_table.set_index("layers"), 3),
        "",
        "## Layer weights",
        "",
        fmt(weights.set_index("weights (z / rules / forest)"), 3),
        "",
        "## Recall of the combined score by event size",
        "",
        "Run-up:",
        "",
        fmt(recall_by("run_up", [0.19, 0.4, 0.8, 1.5, 3.01]), 2),
        "",
        "Volume multiplier:",
        "",
        fmt(recall_by("volume_mult", [2.9, 5, 10, 20.1]), 2),
        "",
        "## Real data: share of days per category",
        "",
        fmt(real_cat.to_frame("share of days"), 4),
        "",
        "## Real data: CRITICAL episodes (score ≥ 85)",
        "",
        fmt(top.set_index("symbol"), 1) if not top.empty else "None.",
        "",
    ]
    REPORT.write_text("\n".join(lines))
    print(f"report: {REPORT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
