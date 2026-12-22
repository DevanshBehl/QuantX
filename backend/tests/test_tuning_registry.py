"""Walk-forward tuning on a synthetic dataset, and the model registry."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sqlalchemy.orm import Session

from app.core.config import DEFAULT_CONFIG_PATH, AppConfig, load_config
from app.core.exceptions import ModelNotFound
from app.data.loader import SnapshotData
from app.features.feature_pipeline import Dataset, build_dataset
from app.features.splits import select
from app.prediction import registry
from app.prediction.artifacts import load_artifact, save_artifact
from app.prediction.models import XGB_DEFAULTS, Climatology, make_logreg
from app.prediction.training import xy
from app.prediction.tuning import (
    LR_GRID,
    fold_metrics,
    make_folds,
    sample_xgb_params,
    tune,
)
from tests.helpers import make_bars


@pytest.fixture(scope="module")
def cfg() -> AppConfig:
    return load_config(DEFAULT_CONFIG_PATH)


@pytest.fixture(scope="module")
def dataset(cfg: AppConfig) -> Dataset:
    kinds = {"SPY": "etf", "AAA": "equity"}
    bars = {
        s: make_bars(2_800, start="2010-01-04", seed=i).assign(quality_flags=0)
        for i, s in enumerate(kinds)
    }
    assets = {s: {"asset_type": t} for s, t in kinds.items()}
    return build_dataset(SnapshotData(Path("synthetic"), "b" * 64, {}, assets, bars), cfg)


@pytest.fixture(scope="module")
def rows(dataset: Dataset) -> pd.DataFrame:
    both = pd.concat([select(dataset.usable, "train"), select(dataset.usable, "val")])
    return both.sort_values(["date", "symbol"]).reset_index(drop=True)


# ---------------------------------------------------------------- search space


def test_sampled_params_stay_in_the_plans_ranges() -> None:
    rng = np.random.default_rng(0)
    for _ in range(200):
        p = sample_xgb_params(rng)
        assert 2 <= p["max_depth"] <= 6
        assert 0.01 <= p["learning_rate"] <= 0.1
        assert 1 <= p["min_child_weight"] <= 20
        assert 0.5 <= p["subsample"] <= 1 and 0.5 <= p["colsample_bytree"] <= 1
        assert 1e-3 <= p["reg_lambda"] <= 10 and 1e-3 <= p["reg_alpha"] <= 10


def test_lr_grid() -> None:
    assert len(LR_GRID) == 13
    assert LR_GRID[0] == pytest.approx(1e-5) and LR_GRID[-1] == pytest.approx(10)


# ---------------------------------------------------------------- tuning


@pytest.fixture(scope="module")
def result(rows: pd.DataFrame, dataset: Dataset):  # type: ignore[no-untyped-def]
    seen = []
    out = tune(rows, dataset.feature_columns, seed=1, n_trials=3, n_jobs=1, progress=seen.append)
    out.progress_calls = len(seen)  # type: ignore[attr-defined]
    return out


def test_every_trial_is_recorded(result) -> None:  # type: ignore[no-untyped-def]
    assert sum(t.model == "logreg" for t in result.trials) == len(LR_GRID)
    xgb = [t for t in result.trials if t.model == "xgb"]
    assert len(xgb) == 3
    assert xgb[0].params == dict(XGB_DEFAULTS)  # trial 0 is the untuned default
    assert all(len(t.fold_log_loss) == 4 and len(t.n_estimators) == 4 for t in xgb)
    assert result.progress_calls == len(result.trials)
    table = result.table()
    assert len(table) == len(result.trials) + 1  # plus climatology
    assert {"mean_log_loss", "fold_1", "fold_4", "max_depth", "C"} <= set(table.columns)


def test_best_is_the_lowest_mean(result) -> None:  # type: ignore[no-untyped-def]
    for model in ("logreg", "xgb"):
        best = result.best(model)
        assert best.mean_log_loss == min(t.mean_log_loss for t in result.trials if t.model == model)


def test_folds_are_walk_forward_and_stay_in_train_val(
    result,
    rows: pd.DataFrame,
    cfg: AppConfig,  # type: ignore[no-untyped-def]
) -> None:
    assert len(result.folds) == 4
    ends = [pd.Timestamp(f["val_end"]) for f in result.folds]
    starts = [pd.Timestamp(f["val_start"]) for f in result.folds]
    assert ends == sorted(ends)
    for f, start in zip(result.folds, starts, strict=True):
        assert pd.Timestamp(f["train_end"]) < start
    assert ends[-1] <= pd.Timestamp(cfg.splits.val_end)  # never into calib or test
    sizes = [f["train_rows"] for f in result.folds]
    assert sizes == sorted(sizes)


def test_tuning_is_reproducible(rows: pd.DataFrame, dataset: Dataset, result) -> None:  # type: ignore[no-untyped-def]
    again = tune(rows, dataset.feature_columns, seed=1, n_trials=3, n_jobs=1)
    assert [t.fold_log_loss for t in again.trials] == [t.fold_log_loss for t in result.trials]


def test_fold_metrics(rows: pd.DataFrame, dataset: Dataset) -> None:
    f = dataset.feature_columns
    folds = make_folds(rows, 4, 5)
    out = fold_metrics(rows, folds, f, lambda tr: Climatology().fit(*xy(tr, f)))
    assert len(out["folds"]) == 4
    assert out["mean"]["log_loss_skill"] == pytest.approx(0, abs=1e-12)
    lr = fold_metrics(rows, folds, f, lambda tr: make_logreg(c=0.01).fit(*xy(tr, f)))
    assert lr["mean"]["log_loss"] == pytest.approx(np.mean([x["log_loss"] for x in lr["folds"]]))


# ---------------------------------------------------------------- registry


def saved(tmp_path: Path, name: str, rows: pd.DataFrame, f: tuple[str, ...]) -> Path:
    model = make_logreg(c=0.01).fit(*xy(rows, f))
    meta = {
        "model_type": name,
        "params": {"C": 0.01},
        "seed": 1,
        "feature_list": list(f),
        "data_snapshot_sha256": "c" * 64,
        "labels": {"horizon": 5, "threshold_mode": "vol_scaled", "k": 0.5},
        "splits": {},
        "split_ranges": {"train": {"rows": len(rows)}},
        "trained_on": "train+val",
    }
    return save_artifact(model, name, meta, tmp_path, datetime(2027, 1, 5, tzinfo=UTC))


def test_register_activate_and_load(
    session: Session, tmp_path: Path, rows: pd.DataFrame, dataset: Dataset
) -> None:
    f = dataset.feature_columns
    a_dir, b_dir = saved(tmp_path, "logreg", rows, f), saved(tmp_path, "xgb", rows, f)
    a = registry.register(
        session,
        a_dir,
        load_artifact(a_dir)[1],
        {"log_loss": 1.07, "ece": 0.02, "roc_auc_ovr": float("nan")},
    )
    b = registry.register(session, b_dir, load_artifact(b_dir)[1])
    assert not a.is_active and not a.is_reliable  # reliable only after calibration
    assert registry.active_version(session) is None
    assert registry.metrics_of(session, a.version) == {"log_loss": 1.07, "ece": 0.02}

    registry.activate(session, a.version)
    assert registry.active_version(session).version == a.version  # type: ignore[union-attr]
    registry.activate(session, b.version)
    assert registry.active_version(session).version == b.version  # type: ignore[union-attr]
    assert not registry.get_version(session, a.version).is_active  # only one at a time

    model, meta = registry.load_model(b)
    assert meta["version"] == b.version
    x, _ = xy(rows.iloc[:20], f)
    assert model.predict_proba(x).shape == (20, 3)
    assert {v.version for v in registry.list_versions(session)} == {a.version, b.version}


def test_unknown_version_and_climatology_are_refused(
    session: Session, tmp_path: Path, rows: pd.DataFrame, dataset: Dataset
) -> None:
    with pytest.raises(ModelNotFound):
        registry.get_version(session, "xgb-19990101-nope")
    folder = saved(tmp_path, "climatology", rows, dataset.feature_columns)
    with pytest.raises(ValueError, match="registered"):
        registry.register(session, folder, load_artifact(folder)[1])
