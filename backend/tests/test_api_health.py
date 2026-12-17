from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.models import Asset, OhlcvBar
from app.database.session import get_sessionmaker


def test_health_ok_on_empty_db(client: TestClient) -> None:
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["db"] == "ok"
    assert body["active_model_version"] is None
    assert body["data_as_of"] is None


def test_health_reports_latest_bar_date(client: TestClient) -> None:
    with get_sessionmaker()() as s:
        _add_bars(s)
    body = client.get("/api/v1/health").json()
    assert body["data_as_of"] == "2024-01-03"


def test_request_id_header_is_echoed(client: TestClient) -> None:
    r = client.get("/api/v1/health", headers={"X-Request-ID": "abc123"})
    assert r.headers["X-Request-ID"] == "abc123"
    assert client.get("/api/v1/health").headers["X-Request-ID"]


def test_unknown_route_uses_error_envelope(client: TestClient) -> None:
    r = client.get("/api/v1/does-not-exist")
    assert r.status_code == 404
    assert set(r.json()["error"]) == {"code", "message", "details"}
    assert r.json()["error"]["code"] == "NOT_FOUND"


def test_openapi_schema_generates(client: TestClient) -> None:
    r = client.get("/openapi.json")
    assert r.status_code == 200
    assert "/api/v1/health" in r.json()["paths"]


def _add_bars(s: Session) -> None:
    a = Asset(symbol="SPY", asset_type="etf")
    s.add(a)
    s.flush()
    for d in (date(2024, 1, 2), date(2024, 1, 3)):
        s.add(
            OhlcvBar(
                asset_id=a.id,
                date=d,
                open=1,
                high=2,
                low=0.5,
                close=1.5,
                volume=10,
                adj_mode="auto_adjust",
                source="test",
            )
        )
    s.commit()
