"""Experiment: can the direction model be extended to index funds listed outside the US?

Separate from the main model in every way: own snapshot folder, own artifacts
(`<artifacts>/funds/`), never registered, never active. The main model's results do not depend on
anything here.

Protocol, fixed before any result was seen:

* **Rows.** Train + validation (to 2020) for choosing, calibration (2021 to mid 2022) to calibrate
  and judge. The test split is locked and is not read.
* **Market context.** These markets close before New York, so a row uses the last *earlier* SPY
  session (`attach_market_context(before_us_close=True)`).
* **Candidates** (CANDIDATES), scored on fund rows only, on the same 4 walk-forward folds. No
  hyperparameter search: the settings are the ones already tuned for the main model.
* **Choice.** Lowest mean fold log loss. Reference: the funds' own class frequencies.
* **Verdict.** The winner is refitted on train + validation, calibrated on the funds' calibration
  rows and judged by the same reliability rule as the main model.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd

from app.core.exceptions import ModelUnavailable
from app.data.loader import SnapshotData
from app.data.sessions import is_global
from app.features.splits import select
from app.prediction.artifacts import MODEL_FILE, load_artifact
from app.prediction.calibration.metrics import evaluate
from app.prediction.models import make_climatology, make_logreg
from app.prediction.training import fit_xgb, xy
from app.prediction.tuning import N_FOLDS, make_folds

FOLDER: Final = "funds"
NAME: Final = "global_funds"


@dataclass(frozen=True)
class Candidate:
    name: str
    model_type: str  # logreg | xgb
    trained_on: str  # pool | pool+funds | funds


CANDIDATES: Final = (
    Candidate("main recipe, main assets only", "logreg", "pool"),
    Candidate("main recipe, main assets + funds", "logreg", "pool+funds"),
    Candidate("main recipe, funds only", "logreg", "funds"),
    Candidate("XGBoost, main assets + funds", "xgb", "pool+funds"),
)
Params = dict[str, dict[str, Any]]  # model type → tuned settings


def merge(main: SnapshotData, funds: SnapshotData) -> SnapshotData:
    """One dataset from the main snapshot and the funds snapshot; its hash covers both."""
    wrong = [s for s in funds.bars if s in main.bars or not is_global(funds.timezone(s))]
    if wrong:
        raise ValueError(f"not separate global listings: {wrong}")
    sha = hashlib.sha256(f"{main.sha256}\n{funds.sha256}".encode()).hexdigest()
    return SnapshotData(
        funds.folder, sha, {}, main.assets | funds.assets, {**main.bars, **funds.bars}
    )


def development_rows(usable: pd.DataFrame) -> pd.DataFrame:
    rows = pd.concat([select(usable, "train"), select(usable, "val")])
    return rows.sort_values(["date", "symbol"], kind="stable").reset_index(drop=True)


def training_rows(rows: pd.DataFrame, funds: set[str], trained_on: str) -> pd.DataFrame:
    is_fund = rows["symbol"].isin(funds)
    keep = {"pool": ~is_fund, "funds": is_fund, "pool+funds": is_fund | True}[trained_on]
    return rows.loc[keep]


def fit(
    c: Candidate,
    rows: pd.DataFrame,
    features: tuple[str, ...],
    params: Params,
    seed: int,
    embargo: int,
) -> Any:
    if c.model_type == "logreg":
        return make_logreg(c=float(params["logreg"]["C"]), seed=seed).fit(*xy(rows, features))
    return fit_xgb(rows, features, seed, embargo, params["xgb"])[0]


def fund_climatology(rows: pd.DataFrame, funds: set[str], features: tuple[str, ...]) -> Any:
    return make_climatology().fit(*xy(training_rows(rows, funds, "funds"), features))


def cross_validate(
    c: Candidate,
    rows: pd.DataFrame,
    funds: set[str],
    features: tuple[str, ...],
    params: Params,
    seed: int,
    embargo: int,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Mean and per-fold metrics on fund rows, and each row's log-loss gain over climatology."""
    per_fold, gains = [], []
    for tr, va in make_folds(rows, N_FOLDS, embargo):
        train = rows.iloc[tr]
        val = training_rows(rows.iloc[va], funds, "funds")
        x, y = xy(val, features)
        ref = fund_climatology(train, funds, features).predict_proba(x)
        model = fit(c, training_rows(train, funds, c.trained_on), features, params, seed, embargo)
        p = np.asarray(model.predict_proba(x), dtype="float64")
        per_fold.append(evaluate(y, p, ref))
        i = np.arange(len(y))
        gains.append(
            pd.DataFrame(
                {
                    "date": val["date"].to_numpy(),
                    "symbol": val["symbol"].to_numpy(),
                    "gain": np.log(p[i, y]) - np.log(ref[i, y]),
                }
            )
        )
    keys = [k for k, v in per_fold[0].items() if isinstance(v, float)]
    mean = {k: float(np.nanmean([f[k] for f in per_fold])) for k in keys}
    return {"mean": mean, "folds": per_fold}, pd.concat(gains, ignore_index=True)


def block_bootstrap(
    gains: pd.DataFrame, block: int = 20, n: int = 2000, seed: int = 0
) -> tuple[float, float]:
    """95% interval of the mean log-loss gain. Whole blocks of consecutive dates are resampled,
    because 5-day labels overlap and the funds move together on the same day."""
    by_date = gains.groupby("date")["gain"].agg(["sum", "count"])
    total, count = by_date["sum"].to_numpy(), by_date["count"].to_numpy()
    days = len(by_date)
    if days < 2 * block:
        raise ValueError("too few dates for a block bootstrap")
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, days - block + 1, size=(n, int(np.ceil(days / block))))
    idx = (starts[:, :, None] + np.arange(block)).reshape(n, -1)
    means = total[idx].sum(axis=1) / count[idx].sum(axis=1)
    lo, hi = np.quantile(means, [0.025, 0.975])
    return float(lo), float(hi)


def select_best(results: dict[str, dict[str, Any]]) -> str:
    return min(results, key=lambda k: float(results[k]["mean"]["log_loss"]))


def newest(
    root: Path, loader: Callable[[Path], tuple[Any, dict[str, Any]]] = load_artifact
) -> tuple[Any, dict[str, Any]]:
    """The newest saved experiment model and its metadata. Looks for the model file, because a fresh
    clone has the metadata without it."""
    folders = list((root / FOLDER / NAME).glob(f"*/{MODEL_FILE}"))
    if not folders:
        raise ModelUnavailable(
            "No experimental fund model yet: run ml/experiments/global_funds.py."
        )
    return loader(max(folders, key=lambda p: p.stat().st_mtime).parent)
