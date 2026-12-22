"""Abstention: when the model should say "not sure" instead of predicting (plan §13.3).

A prediction gets status ABSTAIN, with one or more reason codes, when any check fails:

| Code | Fails when (defaults from `config/default.yaml`, section `abstention`) |
|---|---|
| `LOW_CONFIDENCE` | highest probability < 0.45 |
| `LOW_MARGIN` | highest − second-highest probability < 0.10 |
| `HIGH_ENTROPY` | normalized entropy > 0.95 (probabilities spread almost evenly) |
| `INSUFFICIENT_HISTORY` | fewer than 252 bars of the asset before this day |
| `DATA_QUALITY` | the caller flags the recent data as unreliable (gaps, staleness) |
| `FEATURE_OUT_OF_RANGE` | a feature lies outside the 0.1%–99.9% range seen in training |
| `MODEL_UNRELIABLE` | the model version failed the reliability rule |

Normalized entropy is −Σ p ln p / ln 3: 0 when one class has probability 1, 1 when all three
have ⅓.

`coverage_curve` shows what abstaining buys: as the confidence threshold rises, fewer rows get
a prediction (coverage falls). If abstaining is useful, accuracy on the remaining rows rises.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from app.core.config import AbstentionConfig
from app.prediction.calibration.metrics import log_loss

REASONS: Final = (
    "LOW_CONFIDENCE",
    "LOW_MARGIN",
    "HIGH_ENTROPY",
    "INSUFFICIENT_HISTORY",
    "DATA_QUALITY",
    "FEATURE_OUT_OF_RANGE",
    "MODEL_UNRELIABLE",
)
RANGE_QUANTILES: Final = (0.001, 0.999)


def normalized_entropy(p: npt.ArrayLike) -> npt.NDArray[np.float64]:
    arr = np.clip(np.asarray(p, dtype="float64"), 1e-15, 1.0)
    out: npt.NDArray[np.float64] = -(arr * np.log(arr)).sum(axis=1) / np.log(arr.shape[1])
    return out


def feature_ranges(frame: pd.DataFrame, features: tuple[str, ...]) -> dict[str, list[float]]:
    """The 0.1% and 99.9% quantiles of each feature in the training rows."""
    q = frame.loc[:, list(features)].quantile(list(RANGE_QUANTILES))
    return {
        f: [float(q.at[RANGE_QUANTILES[0], f]), float(q.at[RANGE_QUANTILES[1], f])]
        for f in features
    }


def out_of_range(frame: pd.DataFrame, ranges: dict[str, list[float]]) -> npt.NDArray[np.bool_]:
    """True where any feature is outside its training range (or missing)."""
    bad = np.zeros(len(frame), dtype=bool)
    for f, (lo, hi) in ranges.items():
        v = frame[f].to_numpy(dtype="float64")
        bad |= ~((v >= lo) & (v <= hi))
    return bad


@dataclass(frozen=True)
class Context:
    """Per-row facts other than the probabilities. Arrays have one entry per row."""

    history: npt.NDArray[np.int64] | None = None  # bars before the row
    data_ok: npt.NDArray[np.bool_] | None = None
    feature_in_range: npt.NDArray[np.bool_] | None = None
    model_reliable: bool = True


def abstain(
    p: npt.ArrayLike, cfg: AbstentionConfig, ctx: Context | None = None
) -> tuple[npt.NDArray[np.str_], list[list[str]]]:
    """Status ('OK' or 'ABSTAIN') and reason codes for every row of probabilities `p`."""
    probs = np.asarray(p, dtype="float64")
    ctx = ctx or Context()
    n = len(probs)
    top2 = np.sort(probs, axis=1)[:, ::-1][:, :2]
    failing: dict[str, npt.NDArray[np.bool_]] = {
        "LOW_CONFIDENCE": top2[:, 0] < cfg.min_max_prob,
        "LOW_MARGIN": (top2[:, 0] - top2[:, 1]) < cfg.min_margin,
        "HIGH_ENTROPY": normalized_entropy(probs) > cfg.max_entropy,
        "INSUFFICIENT_HISTORY": (
            np.asarray(ctx.history) < cfg.min_history
            if ctx.history is not None
            else np.zeros(n, dtype=bool)
        ),
        "DATA_QUALITY": (
            ~np.asarray(ctx.data_ok, dtype=bool)
            if ctx.data_ok is not None
            else np.zeros(n, dtype=bool)
        ),
        "FEATURE_OUT_OF_RANGE": (
            ~np.asarray(ctx.feature_in_range, dtype=bool)
            if ctx.feature_in_range is not None
            else np.zeros(n, dtype=bool)
        ),
        "MODEL_UNRELIABLE": np.full(n, not ctx.model_reliable),
    }
    reasons = [[code for code in REASONS if failing[code][i]] for i in range(n)]
    status = np.array(["ABSTAIN" if r else "OK" for r in reasons], dtype="<U7")
    return status, reasons


def coverage_curve(
    y: npt.ArrayLike, p: npt.ArrayLike, thresholds: npt.ArrayLike | None = None
) -> list[dict[str, Any]]:
    """For each threshold on the highest probability: share of rows kept, and accuracy and
    log loss on the kept rows (selective prediction)."""
    y_arr = np.asarray(y, dtype="int64")
    probs = np.asarray(p, dtype="float64")
    top = probs.max(axis=1)
    ts = np.asarray(
        thresholds if thresholds is not None else np.round(np.arange(0.33, 0.71, 0.01), 2)
    )
    rows = []
    for t in ts:
        keep = top >= t
        n = int(keep.sum())
        rows.append(
            {
                "threshold": float(t),
                "coverage": n / len(y_arr),
                "rows": n,
                "accuracy": float((probs[keep].argmax(axis=1) == y_arr[keep]).mean())
                if n
                else float("nan"),
                "log_loss": log_loss(y_arr[keep], probs[keep]) if n else float("nan"),
            }
        )
    return rows


def history_counts(frame: pd.DataFrame) -> npt.NDArray[np.int64]:
    """Number of earlier bars of the same asset for every row of a dataset frame."""
    order = frame.sort_values(["symbol", "date"]).groupby("symbol").cumcount()
    counts: npt.NDArray[np.int64] = order.reindex(frame.index).to_numpy(dtype="int64")
    return counts
