"""Data, market, analysis, anomaly and job endpoints (plan §18.2 #3–#9, #22)."""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.api.deps import provider_factory
from app.core.exceptions import ProviderError
from app.data.types import AssetInfo, CleaningStats
from app.database.models import Job
from app.database.repositories.market import add_quality_report, replace_bars, upsert_asset
from app.database.session import get_sessionmaker
from app.manipulation.synthetic import PumpDump, inject
from app.risk.measures import historical_vol
from app.services.anomaly_service import clear_cache
from tests.helpers import make_bars


def store(symbol: str, bars: pd.DataFrame, asset_type: str = "equity") -> None:
    bars = bars.assign(quality_flags=0)
    with get_sessionmaker()() as s:
        asset = upsert_asset(s, AssetInfo(symbol=symbol, asset_type=asset_type))  # type: ignore[arg-type]
        replace_bars(s, asset.id, bars, bars["date"].min().date(), None, "auto_adjust", "test")
        stats = CleaningStats(
            rows_in=len(bars),
            rows_out=len(bars),
            first_date=bars["date"].min().date(),
            last_date=bars["date"].max().date(),
        )
        add_quality_report(s, asset.id, stats, None)
        s.commit()


def quiet(n: int, seed: int, start: str = "2014-01-01") -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    b = make_bars(n, start=start, seed=seed)
    b["volume"] = 50_000 * np.exp(rng.normal(0, 0.2, n))
    return b


class FakeProvider:
    name = "fake"
    adj_mode = "auto_adjust"

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    def fetch_ohlcv(self, symbol: str, start: date, end: date | None) -> pd.DataFrame:
        if self.fail:
            raise ProviderError("provider down")
        return make_bars(30, start="2024-01-01").assign(symbol=symbol)

    def get_asset_info(self, symbol: str) -> AssetInfo:
        if self.fail:
            raise ProviderError("provider down")
        return AssetInfo(
            symbol=symbol, asset_type="equity", name=f"{symbol} Inc.", timezone="America/New_York"
        )


def use_provider(client: TestClient, provider: Any) -> None:
    client.app.dependency_overrides[provider_factory] = lambda: lambda _name: provider  # type: ignore[attr-defined]


# ---------------------------------------------------------------- market & analysis


def test_ohlcv(client: TestClient) -> None:
    store("AAA", make_bars(100, start="2024-01-01"))
    body = client.get("/api/v1/market/aaa/ohlcv?limit=5").json()  # symbols are upper-cased
    assert body["symbol"] == "AAA" and len(body["bars"]) == 5
    assert body["meta"]["data_nature"] == "historical"
    assert body["bars"][-1]["date"] == body["meta"]["data_as_of"]
    ranged = client.get("/api/v1/market/AAA/ohlcv?start=2024-01-03&end=2024-01-05").json()
    assert [b["date"] for b in ranged["bars"]] == ["2024-01-03", "2024-01-04", "2024-01-05"]
    assert client.get("/api/v1/market/AAA/ohlcv?limit=9999").status_code == 422


def test_market_errors(client: TestClient) -> None:
    store("AAA", make_bars(10))
    r = client.get("/api/v1/market/ZZZ/ohlcv")
    assert r.status_code == 404 and r.json()["error"]["code"] == "ASSET_NOT_FOUND"
    r = client.get("/api/v1/market/AAA/ohlcv?start=2024-02-01&end=2024-01-01")
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_DATE_RANGE"
    r = client.get("/api/v1/market/bad$sym/ohlcv")
    assert r.status_code == 400 and r.json()["error"]["code"] == "INVALID_PARAMETER"


def test_indicators(client: TestClient) -> None:
    store("AAA", make_bars(120, start="2024-01-01"))
    r = client.get("/api/v1/analysis/AAA/indicators?indicators=rsi,bb&start=2024-01-01")
    series = r.json()["series"]
    assert set(series) == {"date", "rsi_14", "bb_upper", "bb_mid", "bb_lower"}
    assert len(series["date"]) == 120
    assert series["rsi_14"][0] is None and series["rsi_14"][-1] is not None  # warm-up → null
    # computed on the full history, so a late window has no warm-up gap
    late = client.get("/api/v1/analysis/AAA/indicators?indicators=sma&start=2024-06-01").json()
    assert all(v is not None for v in late["series"]["sma_50"])
    r = client.get("/api/v1/analysis/AAA/indicators?indicators=rsi,magic")
    assert r.status_code == 400 and "magic" in r.json()["error"]["message"]


def test_data_quality(client: TestClient) -> None:
    store("AAA", make_bars(10))
    body = client.get("/api/v1/data/quality/AAA").json()
    assert body["rows_stored"] == 10 and body["symbol"] == "AAA"
    assert client.get("/api/v1/data/quality/ZZZ").status_code == 404


# ---------------------------------------------------------------- add asset & ingest jobs


def test_add_asset(client: TestClient) -> None:
    use_provider(client, FakeProvider())
    r = client.post("/api/v1/assets", json={"symbol": "new"})
    assert r.status_code == 201
    assert r.json()["symbol"] == "NEW"
    assert r.json()["name"] == "NEW Inc." and r.json()["bars"] == 0
    r = client.post("/api/v1/assets", json={"symbol": "COIN2", "asset_type": "crypto"})
    assert r.json()["asset_type"] == "crypto"
    bad = client.post("/api/v1/assets", json={"symbol": "b@d"})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "INVALID_PARAMETER"


def test_add_asset_provider_failure(client: TestClient) -> None:
    use_provider(client, FakeProvider(fail=True))
    r = client.post("/api/v1/assets", json={"symbol": "NEW"})
    assert r.status_code == 502 and r.json()["error"]["code"] == "PROVIDER_ERROR"


def test_ingest_job(client: TestClient) -> None:
    use_provider(client, FakeProvider())
    r = client.post(
        "/api/v1/data/ingest", json={"symbols": ["aaa", "AAA", "bbb"], "start": "2024-01-01"}
    )
    assert r.status_code == 202
    job = client.get(f"/api/v1/jobs/{r.json()['job_id']}").json()
    # TestClient runs background tasks before returning
    assert job["status"] == "done" and job["progress"] == 1.0
    assert job["payload"]["symbols"] == ["AAA", "BBB"]
    assert job["result_ref"] == "ok=2 failed=0"
    bars = client.get("/api/v1/market/BBB/ohlcv").json()["bars"]
    assert len(bars) > 0


def test_ingest_job_failure_is_recorded(client: TestClient) -> None:
    use_provider(client, FakeProvider(fail=True))
    r = client.post("/api/v1/data/ingest", json={"symbols": ["AAA"], "start": "2024-01-01"})
    job = client.get(f"/api/v1/jobs/{r.json()['job_id']}").json()
    assert job["status"] == "failed" and "provider down" in job["error"]


def test_ingest_validation_and_conflict(client: TestClient) -> None:
    use_provider(client, FakeProvider())
    bad = client.post(
        "/api/v1/data/ingest", json={"symbols": ["AAA"], "start": "2024-02-01", "end": "2024-01-01"}
    )
    assert bad.status_code == 422
    assert (
        client.post("/api/v1/data/ingest", json={"symbols": [], "start": "2024-01-01"}).status_code
        == 422
    )
    with get_sessionmaker()() as s:
        s.add(Job(type="ingest", status="running", progress=0.2))
        s.commit()
    r = client.post("/api/v1/data/ingest", json={"symbols": ["AAA"], "start": "2024-01-01"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "JOB_ALREADY_RUNNING"
    r = client.get("/api/v1/jobs/999")
    assert r.status_code == 404 and r.json()["error"]["code"] == "JOB_NOT_FOUND"


# ---------------------------------------------------------------- anomalies


@pytest.fixture
def market(client: TestClient) -> TestClient:
    """Three quiet assets from 2014; one gets a pump-and-dump near its end."""
    clear_cache()
    for i in range(3):
        b = quiet(1_800, i)
        if i == 0:
            b = inject(
                b,
                1_750,
                PumpDump(run_up=1.5, pump_days=3, volume_mult=12, retrace=0.9, dump_days=4),
            )
        store(f"A{i}", b)
    yield client
    clear_cache()


def test_anomalies_for_symbol(market: TestClient) -> None:
    body = market.get("/api/v1/anomalies/A0?start=2020-01-01").json()
    assert body["meta"]["detector_version"] and body["meta"]["data_nature"] == "model_estimate"
    assert all(0 <= p["score"] <= 100 for p in body["scores"])
    top = body["alerts"][0]
    assert top["category"] in ("HIGH", "CRITICAL") and top["score"] >= 65
    assert top["label_source"] == "unlabeled" and "not evidence" in top["limitations"]
    assert top["episode"]["days"] >= 1
    # the layer scores and weights reproduce the SAS (missing layers drop out of the weights)
    w, layers = body["layer_weights"], top["layers"]
    present = {k: v for k, v in layers.items() if v is not None}
    assert set(layers) == {"statistical", "rules", "isolation_forest"}
    assert all(0 <= v <= 1 for v in present.values())
    sas = 100 * sum(w[k] * v for k, v in present.items()) / sum(w[k] for k in present)
    assert abs(sas - top["score"]) < 0.01
    assert body["category_cuts"] == [40.0, 65.0, 85.0]
    filtered = market.get("/api/v1/anomalies/A0?min_score=65").json()
    assert all(p["score"] >= 65 for p in filtered["scores"])
    assert market.get("/api/v1/anomalies/ZZZ").status_code == 404


def test_anomaly_scan(market: TestClient) -> None:
    body = market.get("/api/v1/anomalies/scan?min_category=high&lookback_days=120").json()
    assert body["min_category"] == "HIGH"
    assert [a["symbol"] for a in body["alerts"]][:1] == ["A0"]
    scores = [a["score"] for a in body["alerts"]]
    assert scores == sorted(scores, reverse=True) and min(scores) >= 65
    assert market.get("/api/v1/anomalies/scan?min_category=nope").status_code == 422


def test_anomalies_need_history(client: TestClient) -> None:
    clear_cache()
    store("AAA", make_bars(200, start="2024-01-01"))  # nothing before the training cut-off
    r = client.get("/api/v1/anomalies/AAA")
    assert r.status_code == 424 and r.json()["error"]["code"] == "INSUFFICIENT_DATA"
    clear_cache()


def test_risk_series(client: TestClient) -> None:
    """hv and drawdown are opt-in groups; their last values match the risk module's."""
    bars = make_bars(120, start="2024-01-01")
    store("AAA", bars)
    body = client.get("/api/v1/analysis/AAA/indicators?indicators=hv,drawdown").json()["series"]
    assert set(body) == {"date", "hv_20", "hv_60", "drawdown"}
    assert body["hv_20"][19] is None and body["hv_20"][20] is not None  # 20 returns need 21 bars
    assert body["hv_60"][-1] == pytest.approx(historical_vol(bars["close"], 60), rel=1e-9)
    closes = bars["close"].to_numpy()
    assert body["drawdown"][-1] == pytest.approx(closes[-1] / closes.max() - 1, rel=1e-9)
    assert all(d <= 0 for d in body["drawdown"])
    default = client.get("/api/v1/analysis/AAA/indicators").json()["series"]
    assert "hv_20" not in default and "drawdown" not in default  # default output unchanged
