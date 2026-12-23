"""The final-evaluation building blocks, on synthetic data (the real test split stays locked)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.core.config import get_config
from app.data.loader import SnapshotData
from app.evaluation.final import (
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
from app.features.feature_pipeline import build_dataset
from app.features.splits import TestSetLocked, select
from app.prediction.models import make_logreg
from app.prediction.training import xy
from tests.helpers import make_bars


def test_unlock_happens_once(tmp_path: Path) -> None:
    lock = unlock(tmp_path, {"git_commit": "abc", "models": ["m1"]})
    assert read_lock(tmp_path) == lock and lock["reruns_acknowledged"] == 0
    assert (tmp_path / "preregistration.json").exists()
    with pytest.raises(AlreadyEvaluated, match="second validation set"):
        unlock(tmp_path, {"git_commit": "def"})
    again = unlock(tmp_path, {"git_commit": "def"}, acknowledge_rerun=True)
    assert again["reruns_acknowledged"] == 1 and again["unlocked_at"] == lock["unlocked_at"]


@pytest.fixture(scope="module")
def ds():  # type: ignore[no-untyped-def]
    bars = {}
    for i, s in enumerate(("SPY", "AAA", "BBB")):
        b = make_bars(3_000, start="2012-01-02", seed=i)  # → late 2023: covers the test split
        b["volume"] = 50_000 * np.exp(np.random.default_rng(i).normal(0, 0.2, len(b)))
        bars[s] = b.assign(quality_flags=0)
    data = SnapshotData(Path("."), "test", {}, {"SPY": {"asset_type": "etf"}}, bars)
    return build_dataset(data, get_config())


def test_test_rows_only_through_the_final_door(ds) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(TestSetLocked):
        select(ds.usable, "test")
    test = locked_test_rows(ds.usable)
    assert len(test) > 0 and test["date"].min() > pd.Timestamp(get_config().splits.calib_end)


def test_model_section(ds) -> None:  # type: ignore[no-untyped-def]
    cfg = get_config()
    feats = ds.feature_columns
    x, y = xy(pd.concat([select(ds.usable, "train"), select(ds.usable, "val")]), feats)
    lr = make_logreg(c=0.01).fit(x, y)
    test = locked_test_rows(ds.usable)
    meta = {"feature_list": list(feats)}
    out = model_section(
        ds.usable,
        test,
        feats,
        [
            FrozenModel("lr-x", "logreg", None, False, lr, meta),
            FrozenModel("lr-y", "logreg", None, True, lr, meta),
        ],
        cfg,
    )
    assert out["rows"] == len(test) and out["assets"] == 3
    clim = out["climatology"]
    assert clim["log_loss_skill"] == pytest.approx(0.0) and abs(sum(clim["base_rates"]) - 1) < 1e-9
    m = out["models"]["lr-x"]
    assert m["metrics"]["n"] == len(test) and "log_loss_skill" in m["metrics"]
    assert set(m["verdict_on_test"]) == {
        "reliable",
        "ece_ok",
        "beats_climatology",
        "curves_in_bands",
    }
    assert m["abstention"]["abstain_share"] == 1.0  # unreliable model → every row abstains
    assert m["abstention"]["reason_share"]["MODEL_UNRELIABLE"] == 1.0
    assert out["models"]["lr-y"]["abstention"]["reason_share"]["MODEL_UNRELIABLE"] == 0.0
    # same estimator, same rows → same metrics regardless of the reliability flag
    assert out["models"]["lr-y"]["metrics"]["log_loss"] == m["metrics"]["log_loss"]


def test_climatology_uses_development_labels_only(ds) -> None:  # type: ignore[no-untyped-def]
    p = climatology_probs(ds.usable, ds.feature_columns, 4)
    dev = pd.concat([select(ds.usable, "train"), select(ds.usable, "val")])
    counts = np.bincount(dev["label"].astype(int), minlength=3)
    rates = (counts + 1) / (counts.sum() + 3)  # Laplace smoothing, as in models.Climatology
    np.testing.assert_allclose(p[0], rates, atol=1e-9)
    assert p.shape == (4, 3)


def test_objectives() -> None:
    section = {
        "climatology": {"log_loss": 1.10},
        "models": {
            "x": {"model_type": "xgb", "metrics": {"log_loss": 1.09, "ece": 0.04}},
            "l": {"model_type": "logreg", "metrics": {"log_loss": 1.095, "ece": 0.06}},
        },
    }
    o = objectives(section)
    assert o["xgb_beats_climatology"] and o["xgb_beats_logreg"] and o["xgb_ece_ok"] and o["met"]
    section["models"]["x"]["metrics"]["ece"] = 0.07
    assert objectives(section)["met"] is False


@pytest.mark.filterwarnings("ignore:A single label was found")  # a one-row fold, by design
def test_walk_forward_section() -> None:
    dates = pd.to_datetime(["2023-01-03", "2023-01-04", "2024-01-03"])
    test = pd.DataFrame({"symbol": "AAA", "date": dates, "label": [2, 0, 1]})
    preds = pd.DataFrame(
        {
            "symbol": "AAA",
            "date": list(dates) + [pd.Timestamp("2025-01-02")],
            "p_down": [0.2, 0.6, 0.3, 0.3],
            "p_side": [0.3, 0.2, 0.4, 0.4],
            "p_up": [0.5, 0.2, 0.3, 0.3],
            "fold": [2023, 2023, 2024, 2025],
            "status": ["OK", "ABSTAIN", "OK", "OK"],
        }
    )
    out = walk_forward_section(preds, test, np.array([[0.3, 0.4, 0.3]]))
    assert out["rows"] == 3 and set(out["folds"]) == {2023, 2024}  # 2025 has no test label
    assert out["folds"][2023]["n"] == 2 and out["abstain_share"] == pytest.approx(1 / 3)
    assert out["metrics"]["accuracy"] == 1.0


def test_detector_section() -> None:
    table = pd.DataFrame(
        {
            "symbol": "AAA",
            "date": pd.bdate_range("2021-01-01", periods=600),
            "sas": np.r_[np.full(300, 10.0), np.full(299, 70.0), [np.nan]],
        }
    )
    out = detector_section(table, [40, 65, 85], pd.Timestamp("2022-02-25"))
    assert out["development"]["days_at_or_above_65"] < out["test"]["days_at_or_above_65"]
    assert 0 <= out["test"]["share_at_or_above_85"] <= 1
