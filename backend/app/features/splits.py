"""Chronological data splits with purging and embargo (plan §11.3).

Rows are split **by date**, the same way for every asset, never shuffled:

    train  ≤ train_end  <  val  ≤ val_end  <  calib  ≤ calib_end  <  test (locked)

Two safeguards remove rows near each boundary, because a 5-day label on the last days of one
split describes prices inside the next one:

* **Purge.** A row whose label window ends after its own split's last day is dropped. Without
  this, the model would be trained on outcomes from the period it is later evaluated on.
* **Embargo.** The first `embargo_days` business days after each boundary are dropped as well,
  a buffer against short-range dependence between neighbouring days.

Every row gets a `split` value: train, val, calib, test, or the reason it was removed
(purge, embargo). The test split is **locked**: `select()` refuses to return it unless the
caller passes `confirm_final=True`, which only the final evaluation does, once.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Final

import numpy as np
import pandas as pd

from app.core.config import SplitsConfig
from app.core.exceptions import QuantXError

log = logging.getLogger(__name__)

SPLITS: Final = ("train", "val", "calib", "test")
REMOVED: Final = ("purge", "embargo")


class TestSetLocked(QuantXError):
    __test__ = False  # not a pytest test class
    status_code, code = 403, "TEST_SET_LOCKED"


def _embargo_end(boundary: date, business_days: int) -> np.datetime64:
    """Last day inside the embargo that follows `boundary` (the last day of a split).

    A weekend boundary rolls back to Friday first, so the embargo always covers exactly
    `business_days` business days after it."""
    return np.busday_offset(np.datetime64(boundary, "D"), business_days, roll="backward")


def assign_splits(dates: pd.Series, label_end: pd.Series, cfg: SplitsConfig) -> pd.Series:
    """The split of every row, from its date and its label's end date."""
    d = pd.to_datetime(dates)
    ends = pd.to_datetime(label_end)
    bounds = [pd.Timestamp(cfg.train_end), pd.Timestamp(cfg.val_end), pd.Timestamp(cfg.calib_end)]

    split = pd.Series("test", index=dates.index, dtype="object")
    split[d <= bounds[2]] = "calib"
    split[d <= bounds[1]] = "val"
    split[d <= bounds[0]] = "train"

    # purge: label reaches past the end of the row's own split
    for name, boundary in zip(SPLITS[:3], bounds, strict=True):
        split[(split == name) & (ends > boundary)] = "purge"

    # embargo: first business days after each boundary
    for boundary in bounds:
        last = pd.Timestamp(_embargo_end(boundary.date(), cfg.embargo_days))
        split[(d > boundary) & (d <= last) & split.isin(SPLITS)] = "embargo"
    return split


def select(frame: pd.DataFrame, split: str, confirm_final: bool = False) -> pd.DataFrame:
    """Rows of one split. The test split needs confirm_final=True (see module docstring)."""
    if split not in SPLITS:
        raise ValueError(f"unknown split {split!r}; expected one of {SPLITS}")
    if split == "test":
        if not confirm_final:
            raise TestSetLocked(
                "The test split is locked. Only the final evaluation may read it "
                "(select(..., confirm_final=True)). Tune and choose models on train/val."
            )
        log.warning("TEST SPLIT ACCESSED: this must happen once, for the final evaluation")
    return frame.loc[frame["split"] == split]


def walk_forward_folds(
    dates: pd.Series,
    label_end: pd.Series,
    n_folds: int = 4,
    embargo_days: int = 5,
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Expanding-window folds for tuning on train + val (positions into `dates`).

    The date range is cut into n_folds + 1 equal blocks. Fold i trains on blocks 0..i and
    validates on block i+1. Training rows whose label ends on or after the validation start
    are purged; validation rows in the first `embargo_days` business days are embargoed.
    """
    if n_folds < 1:
        raise ValueError("n_folds must be ≥ 1")
    d = pd.to_datetime(dates).to_numpy()
    ends = pd.to_datetime(label_end).to_numpy()
    edges = pd.date_range(d.min(), d.max(), periods=n_folds + 2).normalize().to_numpy()
    folds = []
    for i in range(1, n_folds + 1):
        val_start, val_stop = edges[i], edges[i + 1]
        # the day before the validation block plays the role of a split boundary
        boundary = (val_start - np.timedelta64(1, "D")).astype("datetime64[D]")
        embargo_last = np.busday_offset(boundary, embargo_days, roll="backward")
        train = (d < val_start) & (ends < val_start)
        last_block = i == n_folds
        in_val = (d >= val_start) & ((d <= val_stop) if last_block else (d < val_stop))
        val = in_val & (d.astype("datetime64[D]") > embargo_last)
        folds.append((np.flatnonzero(train), np.flatnonzero(val)))
    return folds


def holdout_tail(
    dates: pd.Series,
    label_end: pd.Series,
    fraction: float = 0.2,
    embargo_days: int = 5,
) -> tuple[np.ndarray, np.ndarray]:
    """Split rows (e.g. the training split) into an earlier part and its last `fraction` of the
    date range, with the same purge and embargo as everywhere else. Returns positions.

    Used for early stopping: the tail decides when to stop adding trees, so the validation
    split stays untouched by any fitting decision.
    """
    if not 0 < fraction < 1:
        raise ValueError("fraction must be between 0 and 1")
    d = pd.to_datetime(dates).to_numpy()
    ends = pd.to_datetime(label_end).to_numpy()
    lo, hi = d.min(), d.max()
    start = (lo + (hi - lo) * (1 - fraction)).astype("datetime64[D]")
    boundary = start - np.timedelta64(1, "D")
    embargo_last = np.busday_offset(boundary, embargo_days, roll="backward")
    head = (d < start) & (ends < start)
    tail = d.astype("datetime64[D]") > embargo_last
    return np.flatnonzero(head), np.flatnonzero(tail)
