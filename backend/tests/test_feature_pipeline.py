"""The pooled dataset: one row per asset-day, flags, splits, market context, no look-ahead."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.core.config import DEFAULT_CONFIG_PATH, AppConfig, load_config
from app.data.loader import SnapshotData
from app.features.feature_pipeline import ID_COLUMNS, PRICE_COLUMNS, build_dataset
from app.features.labels import LABEL_COLUMNS
from app.features.market_features import FEATURE_COLUMNS
from app.features.splits import SPLITS
from tests.helpers import make_bars


@pytest.fixture(scope="module")
def cfg() -> AppConfig:
    return load_config(DEFAULT_CONFIG_PATH)


def snapshot(bars: dict[str, pd.DataFrame]) -> SnapshotData:
    types = {"SPY": "etf", "AAA": "equity", "BTC-USD": "crypto"}
    return SnapshotData(
        folder=Path("synthetic"),
        sha256="f" * 64,
        manifest={},
        assets={s: {"asset_type": types[s]} for s in bars},
        bars={s: b.assign(quality_flags=0) for s, b in bars.items()},
    )


@pytest.fixture(scope="module")
def data() -> SnapshotData:
    return snapshot(
        {
            "SPY": make_bars(1_600, start="2017-01-02", seed=1),
            "AAA": make_bars(1_400, start="2017-06-01", seed=2, price=7.0),
            "BTC-USD": make_bars(2_200, start="2017-01-01", freq="D", seed=3, price=1_000.0),
        }
    )


@pytest.fixture(scope="module")
def frame(data: SnapshotData, cfg: AppConfig) -> pd.DataFrame:
    return build_dataset(data, cfg).frame


def test_one_row_per_asset_day(data: SnapshotData, frame: pd.DataFrame) -> None:
    assert len(frame) == sum(len(b) for b in data.bars.values())
    assert not frame.duplicated(["symbol", "date"]).any()
    expected = [
        *ID_COLUMNS,
        *PRICE_COLUMNS,
        *FEATURE_COLUMNS,
        *LABEL_COLUMNS,
        "has_features",
        "has_label",
        "split",
    ]
    assert list(frame.columns) == expected
    assert frame[["date", "symbol"]].equals(
        frame[["date", "symbol"]].sort_values(["date", "symbol"]).reset_index(drop=True)
    )
    assert frame.groupby("symbol")["asset_type"].first().to_dict() == {
        "AAA": "equity",
        "BTC-USD": "crypto",
        "SPY": "etf",
    }


def test_flags_mean_what_they_say(frame: pd.DataFrame) -> None:
    assert frame.loc[frame["has_features"], list(FEATURE_COLUMNS)].notna().all().all()
    assert frame.loc[~frame["has_features"], list(FEATURE_COLUMNS)].isna().any(axis=1).all()
    assert frame["has_label"].equals(frame["label"].notna())


def test_usable_rows(data: SnapshotData, cfg: AppConfig) -> None:
    usable = build_dataset(data, cfg).usable
    assert usable["has_features"].all() and usable["has_label"].all()
    assert set(usable["split"]) <= set(SPLITS)
    assert not usable[list(FEATURE_COLUMNS)].isna().any().any()


def test_latest_is_the_newest_featured_row_per_asset(data: SnapshotData, cfg: AppConfig) -> None:
    latest = build_dataset(data, cfg).latest
    assert sorted(latest["symbol"]) == sorted(data.bars)
    for _, row in latest.iterrows():
        assert row["date"] == data.bars[row["symbol"]]["date"].max()
        assert row["has_features"] and not row["has_label"]  # the future is not known yet


def test_crypto_weekend_gets_fridays_benchmark_values(frame: pd.DataFrame) -> None:
    btc = frame.loc[frame["symbol"] == "BTC-USD"].set_index("date")
    spy = frame.loc[frame["symbol"] == "SPY"].set_index("date")
    sat, fri = pd.Timestamp("2019-03-09"), pd.Timestamp("2019-03-08")
    assert btc.at[sat, "spy_ret_5"] == spy.at[fri, "ret_5"]
    assert btc.at[sat, "spy_hv_20"] == spy.at[fri, "hv_20"]


def test_no_look_ahead_end_to_end(data: SnapshotData, cfg: AppConfig, frame: pd.DataFrame) -> None:
    """Rebuilding from data cut at a date leaves every feature before that date unchanged."""
    cut = pd.Timestamp("2019-06-15")
    early = snapshot(
        {s: b.loc[b["date"] < cut].drop(columns="quality_flags") for s, b in data.bars.items()}
    )
    a = build_dataset(early, cfg).frame.set_index(["symbol", "date"])
    b = frame.set_index(["symbol", "date"]).loc[a.index]
    cols = list(FEATURE_COLUMNS) + ["tau"]
    np.testing.assert_allclose(a[cols].to_numpy(), b[cols].to_numpy(), equal_nan=True)


def test_metadata(data: SnapshotData, cfg: AppConfig) -> None:
    ds = build_dataset(data, cfg)
    assert ds.snapshot_sha256 == "f" * 64
    assert ds.feature_columns == FEATURE_COLUMNS
    assert ds.params["labels"]["horizon"] == cfg.labels.horizon
    assert ds.params["splits"]["train_end"] == "2018-12-31"
    assert ds.params["benchmark"] == "SPY"


def test_label_settings_come_from_config(data: SnapshotData, cfg: AppConfig) -> None:
    fixed = cfg.model_copy(
        update={"labels": cfg.labels.model_copy(update={"threshold_mode": "fixed"})}
    )
    tau = build_dataset(data, fixed).frame["tau"].dropna().unique()
    assert tau.tolist() == [cfg.labels.fixed_threshold]


def test_missing_benchmark_is_an_error(data: SnapshotData, cfg: AppConfig) -> None:
    no_spy = snapshot({s: b for s, b in data.bars.items() if s != "SPY"})
    with pytest.raises(ValueError, match="benchmark"):
        build_dataset(no_spy, cfg)
