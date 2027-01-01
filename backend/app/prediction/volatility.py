"""Experiment: how much will a price move over the next 5 and 20 sessions (not which way)?

Separate from the direction model: own artifact folder (`<artifacts>/volatility/`), never
registered, and not used by signals, position sizes or backtests.

Protocol, fixed before any result was seen:

* **Target.** The mean squared daily log return over the next h bars (a daily variance).
* **Simple guesses** (SIMPLE): recent volatility continues, measured in four usual ways.
* **Candidates** (CANDIDATES): one formula for every asset, log variance = a weighted sum of the
  asset's own log variance over several windows, and optionally daily ranges and SPY's volatility.
  It is fitted with a gamma loss, which is the QLIKE score used for judging.
* **Choice.** Lowest QLIKE, averaged over both horizons, in walk-forward folds up to 2020.
* **Verdict**, for each group and horizon: better than *every* simple guess in the folds and again
  on the calibration period (2021 to mid 2022), with a bootstrap interval above zero there.
  The test split is locked and is not read.

Added after the verdict, which it does not change: where the formula failed, the app shows the
simple guess with the best score in the folds instead (`fallback`), and says so.

QLIKE = actual/forecast − ln(actual/forecast) − 1: zero when perfect, and the standard score for
variance forecasts because it does not let the most volatile assets dominate.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd
from sklearn.linear_model import GammaRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from app.core.config import SplitsConfig
from app.core.exceptions import ModelUnavailable
from app.data.loader import SnapshotData
from app.data.sessions import is_global
from app.features.market_features import MAX_CONTEXT_AGE, segment_ids
from app.features.splits import assign_splits
from app.prediction.artifacts import METADATA_FILE, git_commit, library_versions, make_version

FOLDER: Final = "volatility"
HORIZONS: Final = (5, 20)
FLOOR: Final = 1e-6  # smallest daily variance (0.1% a day): log of zero does not exist
LONG: Final = 250
RANGE_SHARE: Final = 0.8  # share of outcomes the price range should contain

OWN: Final = ("var_5", "var_20", "var_60", f"var_{LONG}")
RANGES: Final = ("range_1", "range_5", "range_20", "fall_5")
MARKET: Final = ("spy_var_5", "spy_var_20", "spy_range_5")
CANDIDATES: Final[dict[str, tuple[str, ...]]] = {
    "own volatility": OWN,
    "own volatility + daily ranges": OWN + RANGES,
    "own volatility + daily ranges + SPY": OWN + RANGES + MARKET,
}
SIMPLE: Final = {
    "last 5 days": "var_5",
    "last 20 days": "var_20",
    "last 60 days": "var_60",
    "weighted recent days (EWMA)": "ewma",
}
GROUPS: Final = ("US stocks and ETFs", "Crypto", "Global index funds")


def group_of(asset_type: str, timezone: str | None) -> str:
    if asset_type == "crypto":
        return GROUPS[1]
    return GROUPS[2] if is_global(timezone) else GROUPS[0]


def _segment(bars: pd.DataFrame) -> pd.DataFrame:
    r = np.log(bars["close"].astype("float64")).diff()
    sq = r**2
    spread = np.log(bars["high"].astype("float64") / bars["low"].astype("float64")) ** 2
    spread = spread / (4 * np.log(2))  # Parkinson's estimate of the daily variance
    out = pd.DataFrame(index=bars.index)
    for n in (5, 20, 60, LONG):
        out[f"var_{n}"] = sq.rolling(n).mean()
    out["ewma"] = sq.ewm(alpha=0.06, min_periods=60).mean()  # RiskMetrics' 0.94
    for n in (1, 5, 20):
        out[f"range_{n}"] = spread.rolling(n).mean()
    out = np.log(out.clip(lower=FLOOR))
    # falls raise later volatility more than rises do: the falling share of the last 5 days
    out["fall_5"] = (sq.where(r < 0, 0.0).rolling(5).sum() + FLOOR) / (
        sq.rolling(5).sum() + 2 * FLOOR
    )
    for h in HORIZONS:
        out[f"actual_{h}"] = sq.rolling(h).mean().shift(-h).clip(lower=FLOOR)
        out[f"move_{h}"] = r.rolling(h).sum().shift(-h)
        out[f"end_{h}"] = pd.to_datetime(bars["date"]).shift(-h)
    return out


def measures(bars: pd.DataFrame) -> pd.DataFrame:
    """Log variances known at each close, and what then happened. Gaps are never bridged."""
    bars = bars.sort_values("date").reset_index(drop=True)
    parts = [_segment(seg) for _, seg in bars.groupby(segment_ids(bars), sort=True)]
    return pd.concat([bars[["date", "close"]], pd.concat(parts)], axis=1)


def build(data: SnapshotData, benchmark: str) -> pd.DataFrame:
    """One row per asset and day, sorted by date. Markets that close before New York get the
    previous US session, as everywhere else."""
    spy = measures(data.bars[benchmark])[["date", "var_5", "var_20", "range_5"]].dropna()
    spy.columns = pd.Index(["date", *MARKET])
    frames = []
    for symbol, bars in data.bars.items():
        tz = data.timezone(symbol)
        part = pd.merge_asof(
            measures(bars),
            spy,
            on="date",
            allow_exact_matches=not is_global(tz),
            tolerance=pd.Timedelta(days=MAX_CONTEXT_AGE),
        )
        part.insert(0, "symbol", symbol)
        part.insert(1, "group", group_of(data.asset_type(symbol), tz))
        frames.append(part)
    frame = pd.concat(frames, ignore_index=True)
    return frame.sort_values(["date", "symbol"], kind="stable").reset_index(drop=True)


def known(frame: pd.DataFrame) -> pd.Series:
    """Rows where every candidate and every simple guess can be computed."""
    return frame[[*CANDIDATES["own volatility + daily ranges + SPY"], "ewma"]].notna().all(axis=1)


def labelled(frame: pd.DataFrame, h: int, splits: SplitsConfig) -> pd.DataFrame:
    """Rows usable for horizon h, with their split (purged and embargoed by the label's end)."""
    rows = frame.loc[known(frame) & frame[f"actual_{h}"].notna()]
    return rows.assign(split=assign_splits(rows["date"], rows[f"end_{h}"], splits))


@dataclass(frozen=True)
class Formula:
    """A fitted forecast: log daily variance = intercept + Σ weight × feature."""

    features: tuple[str, ...]
    weights: tuple[float, ...]
    intercept: float

    def variance(self, rows: pd.DataFrame) -> np.ndarray:
        x = rows[list(self.features)].to_numpy("float64")
        out: np.ndarray = np.exp(x @ np.array(self.weights) + self.intercept)
        return out


def simple_formula(name: str) -> Formula:
    return Formula((SIMPLE[name],), (1.0,), 0.0)


def fit(rows: pd.DataFrame, features: tuple[str, ...], h: int) -> Formula:
    y = rows[f"actual_{h}"].to_numpy("float64")
    scale = float(y.mean())  # keeps the optimiser's numbers near 1
    model = make_pipeline(StandardScaler(), GammaRegressor(alpha=1e-4, max_iter=1000))
    model.fit(rows[list(features)].to_numpy("float64"), y / scale)
    std, reg = model[0], model[1]
    weights = reg.coef_ / std.scale_
    intercept = float(reg.intercept_ - (weights * std.mean_).sum() + np.log(scale))
    return Formula(features, tuple(float(w) for w in weights), intercept)


def qlike(actual: np.ndarray, forecast: np.ndarray) -> np.ndarray:
    ratio = actual / forecast
    out: np.ndarray = ratio - np.log(ratio) - 1
    return out


def losses(rows: pd.DataFrame, h: int, formulas: dict[str, Formula]) -> pd.DataFrame:
    """QLIKE per row for each simple guess and each formula."""
    actual = rows[f"actual_{h}"].to_numpy("float64")
    out = {n: qlike(actual, np.exp(rows[c].to_numpy("float64"))) for n, c in SIMPLE.items()}
    out |= {n: qlike(actual, f.variance(rows)) for n, f in formulas.items()}
    return pd.DataFrame(out).assign(group=rows["group"].to_numpy(), date=rows["date"].to_numpy())


def move_quantiles(rows: pd.DataFrame, f: Formula, h: int) -> tuple[float, float]:
    """Where the h-day move fell, in units of its forecast size: the ends of the price range."""
    z = rows[f"move_{h}"].to_numpy("float64") / np.sqrt(f.variance(rows) * h)
    tail = (1 - RANGE_SHARE) / 2
    lo, hi = np.quantile(z, [tail, 1 - tail])
    return float(lo), float(hi)


def coverage(rows: pd.DataFrame, f: Formula, h: int, q: tuple[float, float]) -> float:
    z = rows[f"move_{h}"].to_numpy("float64") / np.sqrt(f.variance(rows) * h)
    return float(((z >= q[0]) & (z <= q[1])).mean())


def save(root: Path, metadata: dict[str, Any], when: datetime | None = None) -> Path:
    """The formula is a few numbers, so it is stored in the (versioned) metadata itself."""
    when = when or datetime.now(UTC)
    commit = git_commit()
    base, n = make_version("volatility", when, commit), 1
    folder = root / FOLDER / base
    while folder.exists():
        n += 1
        folder = root / FOLDER / f"{base}-{n}"
    folder.mkdir(parents=True)
    head = {
        "version": folder.name,
        "created_at": when.isoformat(timespec="seconds"),
        "git_commit": commit,
        "libraries": library_versions(),
    }
    (folder / METADATA_FILE).write_text(json.dumps(head | metadata, indent=2) + "\n")
    return folder


def newest(root: Path) -> dict[str, Any]:
    found = [json.loads(p.read_text()) for p in (root / FOLDER).glob(f"*/{METADATA_FILE}")]
    if not found:
        raise ModelUnavailable("No volatility forecast yet: run ml/experiments/volatility.py.")
    return max(found, key=lambda m: (str(m["created_at"]), str(m["version"])))


def used(meta: dict[str, Any], group: str, h: int) -> tuple[str, dict[str, Any]]:
    """What is shown for this group and horizon: ("formula" | "simple", its stored numbers)."""
    entry = meta["horizons"][str(h)]
    method = "formula" if entry["groups"][group]["better"] else "simple"
    return method, entry[method]


def formula(entry: dict[str, Any]) -> Formula:
    return Formula(tuple(entry["features"]), tuple(entry["weights"]), float(entry["intercept"]))
