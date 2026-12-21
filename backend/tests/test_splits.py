"""Chronological splits: boundaries, purge, embargo, the locked test set, walk-forward folds."""

from __future__ import annotations

import logging
from datetime import date

import numpy as np
import pandas as pd
import pytest

from app.core.config import SplitsConfig
from app.features.splits import (
    REMOVED,
    SPLITS,
    TestSetLocked,
    assign_splits,
    select,
    walk_forward_folds,
)

H = 5
CFG = SplitsConfig(
    train_end=date(2018, 12, 31),  # Monday
    val_end=date(2020, 12, 31),  # Thursday
    calib_end=date(2022, 6, 30),  # Thursday
    embargo_days=5,
)


def frame(start: str = "2018-01-01", end: str = "2023-12-29", freq: str = "B") -> pd.DataFrame:
    """One asset's dates with h-bar label windows (NaT for the last h rows)."""
    d = pd.Series(pd.date_range(start, end, freq=freq))
    return pd.DataFrame({"date": d, "label_end": d.shift(-H)})


@pytest.fixture(scope="module")
def split_frame() -> pd.DataFrame:
    f = frame()
    f["split"] = assign_splits(f["date"], f["label_end"], CFG)
    return f


def test_every_row_gets_a_known_split(split_frame: pd.DataFrame) -> None:
    assert set(split_frame["split"]) == set(SPLITS) | set(REMOVED)


def test_splits_are_ordered_and_respect_boundaries(split_frame: pd.DataFrame) -> None:
    g = split_frame.groupby("split")["date"]
    first, last = g.min(), g.max()
    assert last["train"] <= pd.Timestamp(CFG.train_end) < first["val"]
    assert last["val"] <= pd.Timestamp(CFG.val_end) < first["calib"]
    assert last["calib"] <= pd.Timestamp(CFG.calib_end) < first["test"]


@pytest.mark.parametrize(
    ("name", "end"), [("train", CFG.train_end), ("val", CFG.val_end), ("calib", CFG.calib_end)]
)
def test_no_label_reaches_into_the_next_split(
    split_frame: pd.DataFrame, name: str, end: date
) -> None:
    rows = split_frame.loc[split_frame["split"] == name]
    assert (rows["label_end"] <= pd.Timestamp(end)).all()


def test_purge_removes_exactly_the_overlapping_labels(split_frame: pd.DataFrame) -> None:
    purged = split_frame.loc[split_frame["split"] == "purge"]
    assert len(purged) == 3 * H  # the last h rows before each of the three boundaries
    for end in (CFG.train_end, CFG.val_end, CFG.calib_end):
        b = pd.Timestamp(end)
        near = purged.loc[(purged["date"] <= b) & (purged["date"] > b - pd.Timedelta(days=10))]
        assert len(near) == H
        assert (near["label_end"] > b).all()


def test_embargo_is_five_business_days_after_each_boundary(split_frame: pd.DataFrame) -> None:
    emb = split_frame.loc[split_frame["split"] == "embargo", "date"].dt.date.tolist()
    assert emb == [
        *pd.bdate_range("2019-01-01", "2019-01-07").date,
        *pd.bdate_range("2021-01-01", "2021-01-07").date,
        *pd.bdate_range("2022-07-01", "2022-07-07").date,
    ]
    assert len(emb) == 3 * CFG.embargo_days


def test_weekend_boundary_embargoes_the_same_number_of_business_days() -> None:
    cfg = CFG.model_copy(update={"train_end": date(2019, 1, 5)})  # a Saturday
    f = frame()
    s = assign_splits(f["date"], f["label_end"], cfg)
    emb = f.loc[(s == "embargo") & (f["date"] < "2020-01-01"), "date"]
    assert emb.dt.date.tolist() == list(pd.bdate_range("2019-01-07", "2019-01-11").date)


def test_crypto_weekends_inside_the_embargo_are_removed_too() -> None:
    f = frame(freq="D")
    f["split"] = assign_splits(f["date"], f["label_end"], CFG)
    window = f.loc[(f["date"] > "2018-12-31") & (f["date"] <= "2019-01-07"), "split"]
    assert (window == "embargo").all() and len(window) == 7


def test_zero_embargo() -> None:
    f = frame()
    s = assign_splits(f["date"], f["label_end"], CFG.model_copy(update={"embargo_days": 0}))
    assert "embargo" not in set(s)


def test_same_date_same_split_for_every_asset() -> None:
    a, b = frame(), frame(start="2015-06-01")
    both = pd.concat([a.assign(sym="A"), b.assign(sym="B")], ignore_index=True)
    both["split"] = assign_splits(both["date"], both["label_end"], CFG)
    per_date = both.groupby("date")["split"].nunique()
    assert (per_date == 1).all()


# ---------------------------------------------------------------- locked test set


def test_test_split_is_locked(split_frame: pd.DataFrame) -> None:
    with pytest.raises(TestSetLocked) as exc:
        select(split_frame, "test")
    assert exc.value.code == "TEST_SET_LOCKED"


def test_confirmed_test_access_is_logged(
    split_frame: pd.DataFrame, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        rows = select(split_frame, "test", confirm_final=True)
    assert (rows["split"] == "test").all() and len(rows) > 0
    assert "TEST SPLIT ACCESSED" in caplog.text


def test_select_other_splits(split_frame: pd.DataFrame) -> None:
    for name in ("train", "val", "calib"):
        assert (select(split_frame, name)["split"] == name).all()
    with pytest.raises(ValueError, match="unknown split"):
        select(split_frame, "purge")


# ---------------------------------------------------------------- walk-forward folds


@pytest.fixture(scope="module")
def tuning() -> pd.DataFrame:
    return frame(start="2010-01-01", end="2020-12-31")


def test_folds_are_expanding_and_chronological(tuning: pd.DataFrame) -> None:
    folds = walk_forward_folds(tuning["date"], tuning["label_end"], n_folds=4, embargo_days=5)
    assert len(folds) == 4
    d = tuning["date"].to_numpy()
    sizes = [len(tr) for tr, _ in folds]
    assert sizes == sorted(sizes) and sizes[0] > 0
    for train, val in folds:
        assert len(val) > 0 and not set(train) & set(val)
        assert d[train].max() < d[val].min()
        # purge: no training label reaches the validation block
        assert tuning["label_end"].to_numpy()[train].max() < d[val].min()
    assert d[folds[-1][1]].max() == d.max()  # the last fold validates up to the end


def test_fold_embargo_drops_five_business_days(tuning: pd.DataFrame) -> None:
    (train, val), *_ = walk_forward_folds(tuning["date"], tuning["label_end"], n_folds=4)
    d = tuning["date"]
    last_train, first_val = d.iloc[train].max(), d.iloc[val].min()
    # between them: the h purged training rows, then the embargoed validation days
    assert np.busday_count(last_train.date(), first_val.date()) - 1 == H + 5


def test_folds_reject_bad_n(tuning: pd.DataFrame) -> None:
    with pytest.raises(ValueError):
        walk_forward_folds(tuning["date"], tuning["label_end"], n_folds=0)
