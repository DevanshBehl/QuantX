"""GET /assets, /models and /models/{version}."""

from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

from app.database.models import Asset, ModelMetric, ModelVersion, OhlcvBar
from app.database.session import get_sessionmaker


def seed() -> None:
    with get_sessionmaker()() as s:
        spy = Asset(symbol="SPY", asset_type="etf", name="SPDR S&P 500")
        btc = Asset(symbol="BTC-USD", asset_type="crypto")
        s.add_all([spy, btc])
        s.flush()
        for d in (date(2024, 1, 2), date(2024, 1, 3)):
            s.add(
                OhlcvBar(
                    asset_id=spy.id,
                    date=d,
                    open=1,
                    high=1,
                    low=1,
                    close=1,
                    volume=10,
                    adj_mode="auto_adjust",
                    source="test",
                )
            )
        v = ModelVersion(
            version="logreg-20270101-abc1234-sigmoid",
            model_type="logreg",
            calibration_method="sigmoid",
            horizon=5,
            threshold_mode="vol_scaled",
            threshold_k=0.5,
            feature_list=["hv_20"],
            config={"params": {"C": 0.001}},
            data_snapshot_sha256="d" * 64,
            split_ranges={},
            artifact_path="x",
            is_active=True,
            is_reliable=False,
        )
        s.add(v)
        s.flush()
        s.add(ModelMetric(model_version_id=v.id, split="calib", metric_name="log_loss", value=1.1))
        s.commit()


def test_assets(client: TestClient) -> None:
    seed()
    body = client.get("/api/v1/assets").json()
    assert [a["symbol"] for a in body] == ["BTC-USD", "SPY"]
    spy = body[1]
    assert (
        spy["bars"] == 2 and spy["first_date"] == "2024-01-02" and spy["last_date"] == "2024-01-03"
    )
    assert body[0]["bars"] == 0 and body[0]["first_date"] is None
    assert [a["symbol"] for a in client.get("/api/v1/assets?type=crypto").json()] == ["BTC-USD"]
    assert client.get("/api/v1/assets?type=bond").status_code == 422


def test_models(client: TestClient) -> None:
    seed()
    body = client.get("/api/v1/models").json()
    assert len(body) == 1
    m = body[0]
    assert m["version"] == "logreg-20270101-abc1234-sigmoid"
    assert m["is_active"] and not m["is_reliable"]
    assert m["metrics"] == {"calib": {"log_loss": 1.1}}
    detail = client.get(f"/api/v1/models/{m['version']}").json()
    assert detail["feature_list"] == ["hv_20"] and detail["config"]["params"]["C"] == 0.001
    assert client.get("/api/v1/health").json()["active_model_version"] == m["version"]


def test_unknown_model_uses_error_envelope(client: TestClient) -> None:
    r = client.get("/api/v1/models/xgb-19990101-nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "MODEL_NOT_FOUND"
