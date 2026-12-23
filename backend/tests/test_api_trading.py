"""Predictions, signals and risk endpoints (plan §18.2 #10, #14–#17)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_config
from app.database.session import get_sessionmaker
from app.features.splits import select
from app.prediction import registry
from app.prediction.artifacts import save_artifact
from app.prediction.calibration.abstention import feature_ranges
from app.prediction.models import make_logreg
from app.prediction.training import xy
from app.services import anomaly_service, live_service
from tests.helpers import make_bars
from tests.test_api_market import store


def series(n: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    b = make_bars(n, start="2014-01-01", seed=seed)
    b["volume"] = 50_000 * np.exp(rng.normal(0, 0.2, n))
    return b


def register_model(tmp: Path, reliable: bool) -> str:
    cfg = get_config()
    with get_sessionmaker()() as s:
        ds, _ = live_service._dataset(s, cfg)
        train = select(ds.usable, "train")
        x, y = xy(train, ds.feature_columns)
        model = make_logreg(c=0.01).fit(x, y)
        meta = {
            "model_type": "logreg",
            "params": {"C": 0.01},
            "seed": 42,
            "feature_list": list(ds.feature_columns),
            "classes": ["DOWN", "SIDEWAYS", "UP"],
            "data_snapshot_sha256": "0" * 64,
            "labels": cfg.labels.model_dump(),
            "calibration": "none",
            "trained_on": "train",
            "feature_ranges": feature_ranges(train, ds.feature_columns),
        }
        folder = save_artifact(model, "logreg", meta, tmp)
        row = registry.register(s, folder, {**meta, "version": folder.name}, is_reliable=reliable)
        registry.activate(s, row.version)
        s.commit()
        return row.version


@pytest.fixture
def market(client: TestClient) -> Iterator[TestClient]:
    """SPY and two assets, 2014 → mid-2024 (covers train, val and calib periods)."""
    live_service.clear_cache()
    anomaly_service.clear_cache()
    for i, sym in enumerate(("SPY", "AAA", "BBB")):
        store(sym, series(2_700, i), "etf" if sym == "SPY" else "equity")
    yield client
    live_service.clear_cache()
    anomaly_service.clear_cache()


def test_no_active_model(market: TestClient) -> None:
    r = market.get("/api/v1/predictions/AAA")
    assert r.status_code == 503 and r.json()["error"]["code"] == "MODEL_UNAVAILABLE"


def test_prediction(market: TestClient, tmp_path: Path) -> None:
    version = register_model(tmp_path, reliable=False)
    body = market.get("/api/v1/predictions/aaa").json()
    p = body["probabilities"]
    assert abs(p["up"] + p["down"] + p["sideways"] - 1) < 1e-6
    assert body["model_version"] == version and body["horizon"] == 5
    assert body["meta"]["data_nature"] == "model_estimate"
    assert body["status"] == "ABSTAIN" and "MODEL_UNRELIABLE" in body["abstain_reasons"]
    assert body["predicted_class"] is None and body["in_sample"] is False
    past = market.get("/api/v1/predictions/AAA?as_of=2019-06-03").json()
    assert past["as_of"] <= "2019-06-03" and past["in_sample"] is True
    r = market.get("/api/v1/predictions/AAA?horizon=3")
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_PARAMETER"
    assert market.get("/api/v1/predictions/ZZZ").status_code == 404
    r = market.get("/api/v1/predictions/AAA?as_of=2013-01-01")
    assert r.status_code == 424


def test_signal_is_no_trade_for_unreliable_model(market: TestClient, tmp_path: Path) -> None:
    register_model(tmp_path, reliable=False)
    body = market.get("/api/v1/signals/AAA").json()
    assert body["decision"] == "NO_TRADE" and body["reasons"] == ["MODEL_UNRELIABLE"]
    assert body["position_size_pct"] == 0
    assert body["explanation"].startswith("NO TRADE")
    assert body["manipulation_risk"]["score"] is not None  # detector fitted on 2014–2018
    assert body["costs_used"]["round_trip"] == pytest.approx(0.003)


def test_signals_with_reliable_model(market: TestClient, tmp_path: Path) -> None:
    register_model(tmp_path, reliable=True)
    body = market.get("/api/v1/signals").json()
    assert sum(body["counts"].values()) == 3 and len(body["signals"]) == 3
    for s in body["signals"]:
        assert s["decision"] in ("BUY", "SELL", "HOLD", "NO_TRADE")
        if s["prediction_status"] == "ABSTAIN":
            assert s["decision"] == "NO_TRADE"
        if s["decision"] == "BUY":
            assert s["stop_loss"] < s["entry_reference_price"] < s["take_profit"]
    only = market.get("/api/v1/signals?decision=HOLD").json()
    assert all(s["decision"] == "HOLD" for s in only["signals"])
    assert only["counts"] == body["counts"]
    custom = market.get("/api/v1/signals/AAA?theta_buy=0.3&delta=0.05").json()
    assert custom["thresholds_used"]["theta_buy"] == 0.3
    assert custom["thresholds_used"]["delta"] == 0.05


def test_risk_for_symbol(market: TestClient) -> None:
    body = market.get("/api/v1/risk/AAA?equity=50000").json()
    assert body["stop_loss"] < body["entry_ref"] < body["take_profit"]
    assert body["risk_reward"] == pytest.approx(1.5)
    assert 0 < body["position_pct"] <= 0.20 + 1e-9
    assert body["shares"] == int(body["shares"])
    assert body["risk_amount"] <= 0.01 * 50_000 + 1e-6
    assert body["max_drawdown_hist"] <= 0 and "does not guarantee" in body["note"]
    tight = market.get("/api/v1/risk/AAA?k_sl=1&k_tp=3").json()
    assert tight["risk_reward"] == pytest.approx(3.0)
    assert market.get("/api/v1/risk/AAA?risk_per_trade=0.5").status_code == 422


def test_risk_needs_history(client: TestClient) -> None:
    store("NEW", make_bars(10))
    r = client.get("/api/v1/risk/NEW")
    assert r.status_code == 424 and r.json()["error"]["code"] == "INSUFFICIENT_DATA"


def test_portfolio(market: TestClient) -> None:
    last = market.get("/api/v1/market/AAA/ohlcv?limit=1").json()["bars"][0]["close"]
    body = market.post(
        "/api/v1/risk/portfolio",
        json={
            "equity": 100_000,
            "positions": [
                {"symbol": "AAA", "quantity": 300, "entry_price": last},
                {"symbol": "bbb", "quantity": 10, "entry_price": 50},
            ],
        },
    ).json()
    aaa = next(r for r in body["exposure_by_asset"] if r["symbol"] == "AAA")
    assert aaa["value"] == pytest.approx(300 * last)
    assert body["cash"] == pytest.approx(100_000 - body["market_value"])
    assert body["gross_exposure"] == pytest.approx(body["market_value"] / 100_000)
    assert body["open_risk"] > 0 and body["portfolio_vol"] > 0
    breached = {b["limit"] for b in body["limit_breaches"]}
    assert ("MAX_POSITION" in breached) == (aaa["weight"] > 0.20)
    over = market.post(
        "/api/v1/risk/portfolio",
        json={
            "equity": 1_000,
            "positions": [{"symbol": "AAA", "quantity": 300, "entry_price": 1}],
        },
    ).json()
    assert {"MAX_GROSS_EXPOSURE", "NEGATIVE_CASH"} <= {b["limit"] for b in over["limit_breaches"]}
    empty = market.post("/api/v1/risk/portfolio", json={"equity": 1_000, "positions": []}).json()
    assert empty["cash_pct"] == 1 and empty["portfolio_vol"] is None
    dup = {"equity": 1, "positions": [{"symbol": "AAA", "quantity": 1, "entry_price": 1}] * 2}
    assert market.post("/api/v1/risk/portfolio", json=dup).status_code == 422
    unknown = {"equity": 1, "positions": [{"symbol": "ZZZ", "quantity": 1, "entry_price": 1}]}
    assert market.post("/api/v1/risk/portfolio", json=unknown).status_code == 404


def test_overview_without_model(market: TestClient) -> None:
    body = market.get("/api/v1/overview").json()
    assert body["universe_size"] == 3 and body["data_as_of"]
    assert body["signal_counts"] is None and body["model_summary"] is None
    assert body["latest_backtest"] is None
    assert any("No active model" in n for n in body["notes"])
    dq = body["data_quality"]  # the test store() helper records one ingest report per asset
    assert dq["assets_reported"] == 3 and dq["stale_assets"] == [] and dq["rows_stored"] > 0
    assert dq["last_ingest"] and dq["rejected"] == 0
    assert all(a["score"] >= 40 for a in body["top_alerts"])


def test_overview_with_model(market: TestClient, tmp_path: Path) -> None:
    version = register_model(tmp_path, reliable=False)
    body = market.get("/api/v1/overview?alert_days=3650&top=2").json()
    assert body["signal_counts"] == {"BUY": 0, "SELL": 0, "HOLD": 0, "NO_TRADE": 3}
    model = body["model_summary"]
    assert model["version"] == version and model["is_reliable"] is False
    assert len(body["top_alerts"]) <= 2 and body["alert_days"] == 3650
    scores = [a["score"] for a in body["top_alerts"]]
    assert scores == sorted(scores, reverse=True)
    assert market.get("/api/v1/overview?top=0").status_code == 422


def test_overview_flags_stale_assets(market: TestClient) -> None:
    store("OLD", series(400, 9), "equity")  # ends long before the other assets' last bar
    dq = market.get("/api/v1/overview").json()["data_quality"]
    assert dq["stale_assets"] == ["OLD"] and dq["assets_reported"] == 4
