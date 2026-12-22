"""Detector Layer 3: Isolation Forest over a day's combination of signals (plan §12.2).

Layers 1 and 2 look at one signal or rule at a time. An Isolation Forest (Liu, Ting & Zhou,
2008) looks at all of them together. It builds random trees that split the data at random
values; unusual rows are separated from the rest after only a few splits. That catches
*combinations* that are rare even when no single value is extreme: for example, a large range
and heavy volume on a day the price barely moved.

**Inputs** (9 per bar): z_ret, z_vol, z_range, z_ret5 from Layer 1, plus the model features
vol_ratio_20, vol_ratio_10_60, hl_range, pv_corr_20 and gap.

**Trailing fit.** One forest is fitted on all assets pooled, using only a window of
`window_years` (default 3) years that ends **before** the period it scores. `score_by_year`
refits at the start of every calendar year, so each score comes from a forest that never saw
that day or anything after it.

**S_if.** The raw anomaly score (`−score_samples`, higher = more unusual) is converted into
its percentile among the forest's own training rows: S_if = 0.99 means "more unusual than 99%
of the trailing window". Rows with any input missing get no score.

Settings: 300 trees, 256 samples per tree, seeded (plan §12.2).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd
from sklearn.ensemble import IsolationForest

IF_INPUTS: Final = (
    "z_ret",
    "z_vol",
    "z_range",
    "z_ret5",
    "vol_ratio_20",
    "vol_ratio_10_60",
    "hl_range",
    "pv_corr_20",
    "gap",
)
N_ESTIMATORS: Final = 300
MAX_SAMPLES: Final = 256
MIN_TRAIN_ROWS: Final = 1_000


@dataclass
class IsolationLayer:
    model: Any
    reference: npt.NDArray[np.float64]  # sorted anomaly scores of the training rows
    train_start: pd.Timestamp
    train_end: pd.Timestamp  # exclusive
    n_train: int

    @classmethod
    def fit(
        cls, frame: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp, seed: int = 42
    ) -> IsolationLayer:
        """Fit on rows with start ≤ date < end and every input present."""
        rows = frame.loc[(frame["date"] >= start) & (frame["date"] < end), list(IF_INPUTS)]
        x = rows.dropna().to_numpy(dtype="float64")
        if len(x) < MIN_TRAIN_ROWS:
            raise ValueError(
                f"Isolation Forest needs ≥ {MIN_TRAIN_ROWS} complete rows, got {len(x)}"
            )
        model = IsolationForest(
            n_estimators=N_ESTIMATORS,
            max_samples=MAX_SAMPLES,
            contamination="auto",
            random_state=seed,
        ).fit(x)
        reference = np.sort(-model.score_samples(x))
        return cls(model, reference, start, end, len(x))

    def raw_score(self, frame: pd.DataFrame) -> pd.Series:
        """−score_samples: higher = more unusual. NaN where an input is missing."""
        x = frame.loc[:, list(IF_INPUTS)]
        ok = x.notna().all(axis=1).to_numpy()
        out = np.full(len(frame), np.nan)
        if ok.any():
            out[ok] = -self.model.score_samples(x.to_numpy(dtype="float64")[ok])
        return pd.Series(out, index=frame.index, name="if_score")

    def percentile(self, raw: npt.ArrayLike) -> npt.NDArray[np.float64]:
        """Share of training rows with a lower anomaly score (0 to 1)."""
        r = np.asarray(raw, dtype="float64")
        pct = np.searchsorted(self.reference, r, side="right") / len(self.reference)
        return np.where(np.isnan(r), np.nan, pct)

    def score(self, frame: pd.DataFrame) -> pd.DataFrame:
        raw = self.raw_score(frame)
        return pd.DataFrame(
            {"if_score": raw, "s_if": self.percentile(raw.to_numpy())}, index=frame.index
        )


def fit_yearly(
    frame: pd.DataFrame, window_years: int = 3, seed: int = 42
) -> dict[int, IsolationLayer]:
    """One forest per calendar year in `frame`, each fitted on the `window_years` years before
    that year. Years without enough earlier data get no forest."""
    dates = pd.to_datetime(frame["date"])
    layers: dict[int, IsolationLayer] = {}
    for year in sorted(dates.dt.year.unique()):
        start = pd.Timestamp(year=int(year), month=1, day=1)
        try:
            layers[int(year)] = IsolationLayer.fit(
                frame, start - pd.DateOffset(years=window_years), start, seed
            )
        except ValueError:
            continue
    return layers


def score_with(layers: dict[int, IsolationLayer], frame: pd.DataFrame) -> pd.DataFrame:
    """Score every row with the forest of its calendar year (NaN where there is none).

    Returns if_score, s_if and if_fit_end (the exclusive end of that forest's training window).
    `frame` may hold other series than the forests were fitted on, e.g. synthetic ones."""
    out = pd.DataFrame(
        {"if_score": np.nan, "s_if": np.nan, "if_fit_end": pd.NaT}, index=frame.index
    )
    years = pd.to_datetime(frame["date"]).dt.year
    for year, layer in layers.items():
        rows = years == year
        if not rows.any():
            continue
        scored = layer.score(frame.loc[rows])
        out.loc[rows, "if_score"] = scored["if_score"]
        out.loc[rows, "s_if"] = scored["s_if"]
        out.loc[rows, "if_fit_end"] = layer.train_end
    return out


def score_by_year(frame: pd.DataFrame, window_years: int = 3, seed: int = 42) -> pd.DataFrame:
    """S_if for every row, each calendar year scored by a forest fitted on the `window_years`
    years before it. Years without enough earlier data stay unscored (NaN).

    `frame`: rows from all assets with a `date` column and the IF_INPUTS columns.
    Returns if_score, s_if and if_fit_end (the exclusive end of the training window used).
    """
    return score_with(fit_yearly(frame, window_years, seed), frame)
