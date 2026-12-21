"""Model factories, training on a synthetic dataset, and artifact round trips."""

from __future__ import annotations

import csv
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.core.config import DEFAULT_CONFIG_PATH, AppConfig, load_config
from app.data.loader import SnapshotData
from app.features.feature_pipeline import Dataset, build_dataset
from app.features.splits import holdout_tail, select
from app.prediction import artifacts
from app.prediction.models import Climatology, make_logreg, make_xgb
from app.prediction.training import breakdown, fit_xgb, train_baselines, xy
from tests.helpers import make_bars

# ---------------------------------------------------------------- climatology


def test_climatology_predicts_smoothed_class_frequencies() -> None:
    y = np.array([0, 0, 1, 2, 2, 2])
    model = Climatology(alpha=1.0).fit(np.zeros((6, 4)), y)
    expected = np.array([3, 2, 4]) / 9  # counts (2, 1, 3) + 1 each, over 6 + 3
    np.testing.assert_allclose(model.class_prior_, expected)
    proba = model.predict_proba(np.zeros((3, 4)))
    assert proba.shape == (3, 3)
    np.testing.assert_allclose(proba, np.tile(expected, (3, 1)))
    assert model.predict(np.zeros((2, 4))).tolist() == [2, 2]


def test_climatology_never_gives_zero_probability() -> None:
    model = Climatology().fit(np.zeros((5, 1)), np.zeros(5, dtype=int))
    assert (model.class_prior_ > 0).all()


# ---------------------------------------------------------------- factories


@pytest.fixture(scope="module")
def toy() -> tuple[np.ndarray, np.ndarray]:
    """A learnable 3-class problem: class follows the sign of a noisy first feature."""
    rng = np.random.default_rng(1)
    x = rng.normal(size=(1_500, 4))
    score = x[:, 0] + 0.5 * rng.normal(size=1_500)
    y = np.digitize(score, [-0.5, 0.5])
    return x, y


@pytest.mark.parametrize("factory", [lambda: make_logreg(seed=0), lambda: make_xgb(seed=0)])
def test_models_learn_and_output_probabilities(
    factory: object, toy: tuple[np.ndarray, np.ndarray]
) -> None:
    x, y = toy
    model = factory().fit(x[:1_000], y[:1_000])  # type: ignore[operator]
    p = model.predict_proba(x[1_000:])
    assert p.shape == (500, 3)
    np.testing.assert_allclose(p.sum(axis=1), 1.0, atol=1e-6)
    assert (p.argmax(axis=1) == y[1_000:]).mean() > 0.6
    assert list(model.classes_) == [0, 1, 2]


def test_xgb_is_reproducible(toy: tuple[np.ndarray, np.ndarray]) -> None:
    x, y = toy
    params = {"n_estimators": 30}
    a = make_xgb(seed=3, **params).fit(x, y).predict_proba(x)
    b = make_xgb(seed=3, **params).fit(x, y).predict_proba(x)
    assert np.array_equal(a, b)


def test_logreg_scaler_is_inside_the_pipeline(toy: tuple[np.ndarray, np.ndarray]) -> None:
    x, y = toy
    model = make_logreg().fit(x * 1_000 + 5, y)
    assert list(model.named_steps) == ["scale", "clf"]
    np.testing.assert_allclose(model.named_steps["scale"].mean_, (x * 1_000 + 5).mean(axis=0))


# ---------------------------------------------------------------- training on a dataset


@pytest.fixture(scope="module")
def cfg() -> AppConfig:
    return load_config(DEFAULT_CONFIG_PATH)


@pytest.fixture(scope="module")
def dataset(cfg: AppConfig) -> Dataset:
    kinds = {"SPY": "etf", "AAA": "equity", "BBB": "equity"}
    bars = {
        s: make_bars(2_600, start="2010-01-04", seed=i).assign(quality_flags=0)
        for i, s in enumerate(kinds)
    }
    data = SnapshotData(
        Path("synthetic"), "a" * 64, {}, {s: {"asset_type": t} for s, t in kinds.items()}, bars
    )
    return build_dataset(data, cfg)


@pytest.fixture(scope="module")
def trained(dataset: Dataset, cfg: AppConfig) -> list:  # type: ignore[type-arg]
    return train_baselines(dataset, cfg, xgb_params={"max_depth": 2})


def test_train_baselines_fits_three_models_on_train_only(trained: list, dataset: Dataset) -> None:  # type: ignore[type-arg]
    assert [m.name for m in trained] == ["climatology", "logreg", "xgb"]
    n_train = len(select(dataset.usable, "train"))
    n_val = len(select(dataset.usable, "val"))
    for m in trained:
        assert set(m.metrics) == {"train", "val"}  # never calib or test
        assert m.metrics["train"]["n"] == n_train
        assert m.metrics["val"]["n"] == n_val
    assert trained[0].metrics["val"]["log_loss_skill"] == pytest.approx(0)
    assert trained[2].params["max_depth"] == 2


def test_climatology_matches_training_frequencies(trained: list, dataset: Dataset) -> None:  # type: ignore[type-arg]
    _, y = xy(select(dataset.usable, "train"), dataset.feature_columns)
    freq = np.bincount(y, minlength=3) / len(y)
    np.testing.assert_allclose(trained[0].model.class_prior_, freq, atol=1e-3)


def test_importance_covers_every_feature(trained: list, dataset: Dataset) -> None:  # type: ignore[type-arg]
    for m in trained[1:]:
        assert set(m.importance) == set(dataset.feature_columns)
        assert sum(m.importance.values()) == pytest.approx(1.0)
        values = list(m.importance.values())
        assert values == sorted(values, reverse=True)


def test_xgb_early_stopping_never_uses_validation(dataset: Dataset, cfg: AppConfig) -> None:
    train = select(dataset.usable, "train")
    _, info = fit_xgb(train, dataset.feature_columns, seed=0, embargo_days=5)
    assert info["n_estimators"] >= 1
    assert pd.Timestamp(info["early_stopping_holdout_start"]) <= pd.Timestamp(cfg.splits.train_end)
    rows = info["early_stopping_rows"]
    assert rows["fit"] + rows["holdout"] < len(train)  # purge + embargo removed some rows


def test_holdout_tail_purges_and_embargoes() -> None:
    d = pd.Series(pd.bdate_range("2010-01-01", "2018-12-31"))
    ends = d.shift(-5)
    head, tail = holdout_tail(d, ends, fraction=0.2, embargo_days=5)
    assert ends.iloc[head].max() < d.iloc[tail].min()
    between = np.busday_count(d.iloc[head].max().date(), d.iloc[tail].min().date()) - 1
    assert between == 5 + 5  # h purged rows + 5 embargoed days
    assert 0.18 < len(tail) / len(d) < 0.21
    with pytest.raises(ValueError):
        holdout_tail(d, ends, fraction=1.0)


def test_breakdown(trained: list, dataset: Dataset) -> None:  # type: ignore[type-arg]
    val = select(dataset.usable, "val")
    probs = {m.name: m.predict_proba(val, dataset.feature_columns) for m in trained}
    table = breakdown(val, probs, "asset_type")
    assert list(table.columns) == ["rows", "climatology", "logreg", "xgb"]
    assert table["rows"].sum() == len(val)
    assert set(table.index) == {"equity", "etf"}


# ---------------------------------------------------------------- artifacts


def test_artifact_round_trip_reproduces_predictions(
    trained: list,  # type: ignore[type-arg]
    dataset: Dataset,
    tmp_path: Path,
) -> None:
    val = select(dataset.usable, "val")
    when = datetime(2027, 3, 10, tzinfo=UTC)
    for m in trained:
        folder = artifacts.save_artifact(m.model, m.name, {"metrics": m.metrics}, tmp_path, when)
        model, meta = artifacts.load_artifact(folder)
        assert meta["model"] == m.name and meta["version"] == folder.name
        assert folder.name.startswith(f"{m.name}-20270310-")
        assert meta["metrics"]["val"]["n"] == len(val)
        assert set(meta["libraries"]) >= {"python", "numpy", "scikit-learn", "xgboost"}
        again = model.predict_proba(val.loc[:, list(dataset.feature_columns)].to_numpy("float64"))
        assert np.array_equal(again, m.predict_proba(val, dataset.feature_columns))


def test_versions_are_never_overwritten(tmp_path: Path) -> None:
    when = datetime(2027, 1, 2, tzinfo=UTC)
    a = artifacts.save_artifact(Climatology(), "climatology", {}, tmp_path, when)
    b = artifacts.save_artifact(Climatology(), "climatology", {}, tmp_path, when)
    assert a != b and b.name == f"{a.name}-2"
    assert json.loads((a / "metadata.json").read_text())["version"] == a.name


def test_make_version() -> None:
    when = datetime(2027, 3, 10, tzinfo=UTC)
    assert artifacts.make_version("xgb", when, "a1b2c3d4e5") == "xgb-20270310-a1b2c3d"
    assert artifacts.make_version("xgb", when, None) == "xgb-20270310-nogit"


def test_runs_log_appends(tmp_path: Path) -> None:
    artifacts.append_run(tmp_path, {"version": "v1", "model": "xgb", "params": {"a": 1}})
    artifacts.append_run(tmp_path, {"version": "v2", "model": "logreg", "kept": False})
    with (tmp_path / "runs.csv").open() as fh:
        rows = list(csv.DictReader(fh))
    assert [r["version"] for r in rows] == ["v1", "v2"]
    assert json.loads(rows[0]["params"]) == {"a": 1}
    assert rows[1]["kept"] == "False"


def test_git_commit_outside_a_repo(tmp_path: Path) -> None:
    assert artifacts.git_commit(tmp_path) is None
