"""End to end through the public API: ingest → dataset → model → signals → walk-forward →
backtest → overview, on a temporary database with a fake data provider (plan P10: E2E tests).

Each stage is covered in depth elsewhere; this test proves they connect: what one stage writes is
what the next one reads.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core import config as config_module
from app.core.config import AbstentionConfig, get_config
from app.data.provider import AssetInfo
from app.database.session import get_sessionmaker
from app.prediction.walk_forward import Recipe, walk_forward
from app.prediction.wf_store import save_run
from app.services import anomaly_service, live_service
from tests.helpers import make_bars
from tests.test_api_market import use_provider
from tests.test_api_trading import register_model

SYMBOLS = ("SPY", "AAA", "BBB")


class HistoryProvider:
    """Ten years of synthetic daily bars per symbol (deterministic, different per symbol)."""

    name = "fake"
    adj_mode = "auto_adjust"

    def fetch_ohlcv(self, symbol: str, start: date, end: date | None) -> pd.DataFrame:
        seed = SYMBOLS.index(symbol)
        bars = make_bars(2_700, start="2014-01-02", seed=seed)
        rng = np.random.default_rng(seed)
        bars["volume"] = 50_000 * np.exp(rng.normal(0, 0.2, len(bars)))
        return bars.assign(symbol=symbol)

    def get_asset_info(self, symbol: str) -> AssetInfo:
        kind = "etf" if symbol == "SPY" else "equity"
        return AssetInfo(symbol=symbol, asset_type=kind, name=symbol, timezone="America/New_York")


@pytest.fixture
def app(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    monkeypatch.setenv("QUANTX_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    config_module.get_settings.cache_clear()
    live_service.clear_cache()
    anomaly_service.clear_cache()
    use_provider(client, HistoryProvider())
    yield client
    live_service.clear_cache()
    anomaly_service.clear_cache()


def test_pipeline(app: TestClient, tmp_path: Path) -> None:
    # 1. ingest through the API job (background task runs inside the TestClient)
    for sym in SYMBOLS:
        r = app.post(
            "/api/v1/assets",
            json={"symbol": sym, "asset_type": "etf" if sym == "SPY" else "equity"},
        )
        assert r.status_code in (200, 201), r.text
    r = app.post("/api/v1/data/ingest", json={"symbols": list(SYMBOLS), "start": "2014-01-01"})
    job = app.get(f"/api/v1/jobs/{r.json()['job_id']}").json()
    assert job["status"] == "done", job["error"]
    assert app.get("/api/v1/data/quality/AAA").json()["rows_stored"] > 2_000

    # 2. market data and indicators read back what was ingested
    bars = app.get("/api/v1/market/AAA/ohlcv").json()["bars"]
    assert len(bars) > 2_000 and bars[0]["date"] >= "2014-01-02"
    ind = app.get("/api/v1/analysis/AAA/indicators?indicators=rsi,hv").json()["series"]
    assert len(ind["date"]) == len(bars)

    # 3. a model trained on the ingested data, registered and activated
    version = register_model(tmp_path / "models", reliable=False)
    pred = app.get("/api/v1/predictions/AAA").json()
    assert pred["model_version"] == version
    p = pred["probabilities"]
    assert abs(p["up"] + p["down"] + p["sideways"] - 1) < 1e-6

    # 4. unreliable model → the system as designed does not trade
    signals = app.get("/api/v1/signals").json()
    assert signals["counts"]["NO_TRADE"] == len(SYMBOLS)
    assert all("MODEL_UNRELIABLE" in s["reasons"] for s in signals["signals"])

    # 5. walk-forward predictions from the same stored data, saved where the API looks
    cfg = get_config()
    loose = cfg.model_copy(
        update={
            "abstention": AbstentionConfig(
                min_max_prob=0.0, min_margin=0.0, max_entropy=1.1, min_history=1
            )
        }
    )
    with get_sessionmaker()() as s:
        ds, _ = live_service._dataset(s, cfg)
    preds, folds = walk_forward(ds, Recipe("logreg", {"C": 0.01}, "sigmoid"), loose, 2019, 2020)
    save_run(
        preds,
        folds,
        Recipe("logreg", {"C": 0.01}, "sigmoid"),
        tmp_path / "artifacts",
        {"recipe_from": version},
    )
    hist = app.get("/api/v1/predictions/AAA/history?start=2019-01-01&end=2019-12-31").json()
    assert hist["points"] and all(pt["fold"] == 2019 for pt in hist["points"])

    # 6. a backtest job on those predictions (research variant, thresholds opened up)
    body = {
        "symbols": ["AAA", "BBB"],
        "start": "2019-01-02",
        "end": "2020-12-31",
        "reliability_gate": False,
        "name": "pipeline",
        "thresholds": {"theta_buy": 0.0, "theta_sell": 1.0, "delta": 0.0, "rho_min": -1.0},
    }
    r = app.post("/api/v1/backtests", json=body)
    assert r.status_code == 202
    assert app.get(f"/api/v1/jobs/{r.json()['job_id']}").json()["status"] == "done"
    run = app.get(f"/api/v1/backtests/{r.json()['run_id']}").json()
    m = run["metrics"]
    assert run["status"] == "done" and m["n_trades"] > 0
    assert m["model_version"] == version and m["walk_forward_run"]
    assert [p["period"] for p in m["periods"]] == ["validation"]
    trades = app.get(f"/api/v1/backtests/{run['run_id']}/trades?page_size=500").json()
    assert trades["total"] == m["n_trades"]
    first_signal_day = min(t["entry_date"] for t in trades["trades"])
    assert first_signal_day > "2019-01-02"  # fills come the bar after a signal, never the same day

    # 7. the overview sees all of it
    ov = app.get("/api/v1/overview?alert_days=3650").json()
    assert ov["universe_size"] == len(SYMBOLS) and ov["model_summary"]["version"] == version
    assert ov["latest_backtest"]["run_id"] == run["run_id"]
    assert ov["data_quality"]["assets_reported"] == len(SYMBOLS)
