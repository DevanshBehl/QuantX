"""Index funds listed outside the US: data rules, separation from the main model, experiment."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_config
from app.data.cleaning import clean_bars
from app.data.csv_provider import CsvProvider
from app.data.loader import SnapshotData
from app.data.normalize import to_major_unit
from app.data.sessions import is_global
from app.data.snapshot import verify_snapshot
from app.data.types import AssetInfo
from app.database.session import get_sessionmaker
from app.features.feature_pipeline import build_dataset
from app.features.market_features import attach_market_context, market_context
from app.prediction import global_funds as gf
from app.prediction.artifacts import MODEL_FILE, save_artifact
from app.prediction.models import make_logreg
from app.services.ingest_service import ingest
from app.services.market_data import all_bars, fingerprint
from tests.helpers import make_bars, write_csv_dir

NOW = datetime(2026, 12, 18, 23, 0, tzinfo=UTC)
NIFTY, LONDON = "NIFTYBEES.NS", "ISF.L"
INFO = {
    "SPY": {"asset_type": "etf", "currency": "USD", "timezone": "America/New_York"},
    NIFTY: {"asset_type": "equity", "currency": "INR", "timezone": "Asia/Kolkata"},
    LONDON: {"asset_type": "etf", "currency": "GBp", "timezone": "Europe/London"},
}


class Provider(CsvProvider):
    def get_asset_info(self, symbol: str) -> AssetInfo:
        return AssetInfo(symbol=symbol, **INFO[symbol])  # type: ignore[arg-type]


# ---------------------------------------------------------------- data


def _glitched(scale: float, days: int) -> pd.DataFrame:
    bars = make_bars(60)
    cols = ["open", "high", "low", "close"]
    bars.loc[30 : 30 + days - 1, cols] *= scale
    return bars


@pytest.mark.parametrize(("scale", "days"), [(0.1, 2), (0.01, 1), (10, 5)])
def test_bars_at_a_wrong_scale_are_rejected(scale: float, days: int) -> None:
    r = clean_bars(_glitched(scale, days), "etf")
    assert r.stats.scale_glitch == days == r.stats.rejected
    assert r.bars["close"].pct_change().abs().max() < 0.2
    assert r.stats.extreme_returns == 0


def test_lasting_or_smaller_moves_are_kept() -> None:
    crash = _glitched(0.1, 30)  # never comes back: could be real
    assert clean_bars(crash, "equity").stats.scale_glitch == 0
    assert clean_bars(_glitched(0.4, 2), "equity").stats.scale_glitch == 0  # −60%, then back
    assert clean_bars(_glitched(0.1, 2), "crypto").stats.scale_glitch == 0


def test_pence_become_pounds() -> None:
    bars = make_bars(5)
    out, info = to_major_unit(bars, AssetInfo(LONDON, "etf", currency="GBp"))
    assert info.currency == "GBP"
    np.testing.assert_allclose(out["close"], bars["close"] / 100)
    np.testing.assert_allclose(out["volume"], bars["volume"])
    same, info = to_major_unit(bars, AssetInfo("SPY", "etf", currency="USD"))
    assert same is bars and info.currency == "USD"


def test_global_listing_by_time_zone() -> None:
    assert is_global("Asia/Kolkata") and is_global("Europe/London")
    assert not any(is_global(tz) for tz in ("America/New_York", "UTC", None))


# ---------------------------------------------------------------- no look-ahead


def test_only_earlier_us_sessions_are_used() -> None:
    spy = make_bars(120, start="2024-01-01", seed=9)
    ctx = market_context(spy)
    days = pd.Series(spy["date"].iloc[-30:].to_numpy())
    out = attach_market_context(days, ctx, before_us_close=True)
    expected = ctx["spy_ret_5"].iloc[-31:-1].to_numpy()  # the session before, never the same date
    np.testing.assert_allclose(out["spy_ret_5"], expected)


def test_a_stale_us_session_is_missing_not_reused() -> None:
    spy = make_bars(120, start="2024-01-01", seed=9)
    last = spy["date"].iloc[-1]
    days = pd.Series([last + pd.Timedelta(days=n) for n in (1, 7, 8)])
    out = attach_market_context(days, market_context(spy), before_us_close=True)
    assert out["spy_ret_5"].notna().tolist() == [True, True, False]


def test_changing_the_same_day_us_bar_changes_no_fund_feature() -> None:
    bars = {"SPY": make_bars(200, seed=1), NIFTY: make_bars(200, seed=2)}
    moved = bars["SPY"].copy()
    moved.loc[199, ["open", "high", "low", "close"]] *= 1.3
    cfg = get_config()

    def last_row(spy: pd.DataFrame, symbol: str) -> pd.Series:
        ds = build_dataset(SnapshotData(Path("."), "x", {}, INFO, {**bars, "SPY": spy}), cfg)
        rows = ds.frame.loc[ds.frame["symbol"] == symbol]
        return rows.iloc[-1][list(ds.feature_columns)].astype("float64")

    pd.testing.assert_series_equal(last_row(bars["SPY"], NIFTY), last_row(moved, NIFTY))
    assert last_row(bars["SPY"], "SPY")["spy_ret_5"] != last_row(moved, "SPY")["spy_ret_5"]


# ---------------------------------------------------------------- separation and the API


def _ingest(folder: Path, symbols: list[str], root: Path | None = None, **kw: Any) -> Any:
    return ingest(
        get_sessionmaker(),
        Provider(folder),
        symbols,
        date(2020, 1, 1),
        snapshot_root=root,
        now=NOW,
        **kw,
    )


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    write_csv_dir(
        tmp_path / "csv",
        {
            "SPY": make_bars(500, start="2024-01-02"),
            NIFTY: make_bars(500, start="2024-01-02", seed=1, price=250),
            LONDON: make_bars(500, start="2024-01-02", seed=2, price=900),
        },
    )
    return tmp_path / "csv"


def test_funds_stay_out_of_the_main_pool(client: TestClient, folder: Path, tmp_path: Path) -> None:
    _ingest(folder, ["SPY"])
    with get_sessionmaker()() as s:
        before = fingerprint(s)
    size = client.get("/api/v1/overview").json()["universe_size"]
    root = tmp_path / "snaps"
    assert _ingest(folder, [NIFTY], root).snapshot_dir is None  # never in the main snapshot
    own = _ingest(folder, [NIFTY, LONDON], root, funds=[NIFTY, LONDON])
    assert set(verify_snapshot(own.snapshot_dir)["files"]) == {NIFTY, LONDON}
    with get_sessionmaker()() as s:
        assert fingerprint(s) == before and list(all_bars(s)) == ["SPY"]
    assert client.get("/api/v1/overview").json()["universe_size"] == size == 1

    assets = {a["symbol"]: a for a in client.get("/api/v1/assets").json()}
    assert assets[NIFTY]["group"] == "global" and assets[NIFTY]["asset_type"] == "etf"
    assert assets["SPY"]["group"] == "pool" and assets[LONDON]["currency"] == "GBP"
    for path in ("predictions", "signals", "anomalies"):
        error = client.get(f"/api/v1/{path}/{NIFTY}").json()["error"]
        assert error["code"] == "INVALID_PARAMETER" and "outside the US" in error["message"]


def test_risk_uses_the_asset_currency(client: TestClient, folder: Path) -> None:
    _ingest(folder, ["SPY", NIFTY, LONDON])
    risk = client.get(f"/api/v1/risk/{LONDON}").json()
    assert risk["currency"] == "GBP" and risk["entry_ref"] < 30  # pounds, not pence
    assert client.get("/api/v1/risk/SPY").json()["currency"] == "USD"

    def portfolio(*symbols: str) -> dict[str, Any]:
        positions = [{"symbol": s, "quantity": 1, "entry_price": 1} for s in symbols]
        body = {"equity": 100_000, "positions": positions}
        return client.post("/api/v1/risk/portfolio", json=body).json()  # type: ignore[no-any-return]

    assert portfolio(NIFTY)["currency"] == "INR" and portfolio()["currency"] == "USD"
    mixed = portfolio("SPY", NIFTY)["error"]  # no rates stored yet: refused, never added up
    assert mixed["code"] == "INSUFFICIENT_DATA" and "--currencies" in mixed["message"]


def _save_model(root: Path, reliable: bool) -> str:
    features = build_dataset(
        SnapshotData(Path("."), "x", {}, INFO, {"SPY": make_bars(200)}), get_config()
    ).feature_columns
    rng = np.random.default_rng(0)
    x = rng.normal(size=(90, len(features)))
    meta = {
        "feature_list": list(features),
        "feature_ranges": {f: [-1e9, 1e9] for f in features},
        "labels": {"horizon": 5},
        "reliability": {"reliable": reliable},
        "cv": {"log_loss_skill": 0.008},
        "calibration_holdout_metrics": {"log_loss_skill": -0.005, "ece": 0.09},
        "calibration_rows": {"holdout": {"rows": 9, "start": "2022-02-17", "end": "2022-06-23"}},
    }
    model = make_logreg(c=1e-4, seed=0).fit(x, np.arange(90) % 3)
    return save_artifact(model, gf.NAME, meta, root / gf.FOLDER).name


def test_funds_endpoint(
    client: TestClient, folder: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core import config

    monkeypatch.setenv("QUANTX_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    config.get_settings.cache_clear()
    _ingest(folder, ["SPY", NIFTY])
    body = client.get("/api/v1/funds").json()
    assert body["model"] is None and "global_funds.py" in body["note"]  # prices still shown
    assert [f["symbol"] for f in body["funds"]] == [NIFTY] and LONDON in body["missing"]
    assert body["funds"][0]["estimate"] is None and body["funds"][0]["follows"] == "Nifty 50"

    version = _save_model(tmp_path / "artifacts", reliable=False)
    body = client.get("/api/v1/funds").json()
    assert body["model"]["version"] == version and body["note"] is None
    e = body["funds"][0]["estimate"]
    assert sum(e["probabilities"].values()) == pytest.approx(1)
    assert e["as_of"] == body["funds"][0]["last_date"]
    assert e["status"] == "ABSTAIN" and "MODEL_UNRELIABLE" in e["abstain_reasons"]

    # a fresh clone has the metadata but not the (git-ignored) model file
    (tmp_path / "artifacts" / gf.FOLDER / gf.NAME / version / MODEL_FILE).unlink()
    body = client.get("/api/v1/funds").json()
    assert body["model"] is None and body["note"] and body["funds"][0]["estimate"] is None


# ---------------------------------------------------------------- the experiment's own logic


def test_merge_refuses_overlap_and_home_listings() -> None:
    bars = make_bars(5)
    main = SnapshotData(Path("."), "a", {}, {"SPY": INFO["SPY"]}, {"SPY": bars})
    funds = SnapshotData(Path("."), "b", {}, {NIFTY: INFO[NIFTY]}, {NIFTY: bars})
    both = gf.merge(main, funds)
    assert set(both.bars) == {"SPY", NIFTY} and both.sha256 not in ("a", "b")
    with pytest.raises(ValueError, match="not separate"):
        gf.merge(main, main)


def test_training_rows_by_candidate() -> None:
    rows = pd.DataFrame({"symbol": ["SPY", NIFTY, "AAPL"]})
    got = {k: list(gf.training_rows(rows, {NIFTY}, k)["symbol"]) for k in ("pool", "funds")}
    assert got == {"pool": ["SPY", "AAPL"], "funds": [NIFTY]}
    assert len(gf.training_rows(rows, {NIFTY}, "pool+funds")) == 3


def test_development_rows_exclude_the_locked_splits() -> None:
    splits = ["train", "val", "calib", "test"]
    frame = pd.DataFrame({"date": pd.bdate_range("2024-01-01", periods=4), "symbol": "A"})
    assert list(gf.development_rows(frame.assign(split=splits))["split"]) == ["train", "val"]


def test_block_bootstrap_separates_signal_from_noise() -> None:
    days = pd.bdate_range("2015-01-01", periods=600).repeat(3)
    noise = np.random.default_rng(1).normal(0, 0.1, len(days))
    lo, hi = gf.block_bootstrap(pd.DataFrame({"date": days, "gain": noise}))
    assert lo < 0 < hi
    lo, _ = gf.block_bootstrap(pd.DataFrame({"date": days, "gain": noise + 0.05}))
    assert lo > 0
