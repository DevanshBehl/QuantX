"""Market indices: summaries, comparison, and that they stay out of everything else."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_config
from app.data.csv_provider import CsvProvider
from app.data.snapshot import verify_snapshot
from app.database.session import get_sessionmaker
from app.services import index_service
from app.services.ingest_service import ingest
from app.services.market_data import all_bars, fingerprint
from tests.helpers import make_bars, write_csv_dir

NOW = datetime(2026, 12, 18, 23, 0, tzinfo=UTC)


def _ingest(folder: Path, symbols: list[str], root: Path | None = None):  # type: ignore[no-untyped-def]
    return ingest(
        get_sessionmaker(),
        CsvProvider(folder),
        symbols,
        date(2020, 1, 1),
        snapshot_root=root,
        now=NOW,
    )


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    write_csv_dir(
        tmp_path / "csv",
        {
            "SPY": make_bars(300, start="2022-01-03"),
            "^NSEI": make_bars(600, start="2022-01-03", seed=1, price=17_000),
            "^NDX": make_bars(400, start="2022-06-01", seed=2, price=12_000),
        },
    )
    return tmp_path / "csv"


def test_summary_figures() -> None:
    idx = pd.bdate_range("2023-01-02", "2024-06-28")
    close = pd.Series(100.0, index=idx)
    close.loc["2023-06-28"] = 80.0  # exactly one year before the last bar
    close.loc["2024-03-01"] = 200.0
    close.iloc[-2], close.iloc[-1] = 110.0, 121.0
    s = index_service.summarize(close)
    assert s["last_close"] == 121 and s["change_1d"] == pytest.approx(0.1)
    assert s["change_1m"] == pytest.approx(0.21)  # 28 May 2024 closed at 100
    assert s["change_1y"] == pytest.approx(121 / 80 - 1)
    assert s["change_5y"] is None  # the history does not reach back five years
    assert (s["high_1y"], s["low_1y"]) == (200, 80)
    assert s["from_high_1y"] == pytest.approx(121 / 200 - 1)
    assert s["max_drawdown_1y"] == pytest.approx(-0.5)


def test_rebased_aligns_different_holidays_without_filling() -> None:
    days = pd.bdate_range("2024-01-01", "2024-02-09")
    a = pd.Series(range(100, 100 + len(days)), index=days, dtype="float64")
    b = a.iloc[5:] * 10  # starts a week later
    b = b.drop(pd.date_range("2024-01-22", "2024-01-26"))  # closed for a whole week
    b = b.drop(pd.Timestamp("2024-02-02"))  # one Friday holiday: that week uses Thursday
    f = index_service.rebased({"A": a, "B": b}, None)
    assert f.index[0] == pd.Timestamp("2024-01-12")  # first common week
    assert f.iloc[0].tolist() == [100, 100]
    assert pd.isna(f.loc["2024-01-26", "B"]) and pd.notna(f.loc["2024-01-26", "A"])
    assert f.loc["2024-02-02", "B"] == pytest.approx(b["2024-02-01"] / b["2024-01-12"] * 100)


def test_endpoints(client: TestClient, folder: Path) -> None:
    _ingest(folder, ["SPY", "^NDX", "^NSEI"])
    body = client.get("/api/v1/indices").json()
    assert [i["symbol"] for i in body["indices"]] == ["^NSEI", "^NDX"]  # config order, no SPY
    assert "^FTSE" in body["missing"] and "^NSEI" not in body["missing"]

    cmp = client.get("/api/v1/indices/compare", params={"symbols": "^nsei,^NDX"}).json()
    assert cmp["base_date"] == cmp["dates"][0] and cmp["base_date"] >= "2022-06-01"
    assert set(cmp["series"]) == {"^NSEI", "^NDX"}
    assert all(v[0] == 100 and len(v) == len(cmp["dates"]) for v in cmp["series"].values())
    one = client.get("/api/v1/indices/compare", params={"symbols": "^NSEI", "years": 1}).json()
    assert len(one["dates"]) < 56

    def code(symbols: str) -> str:
        r = client.get("/api/v1/indices/compare", params={"symbols": symbols})
        return str(r.json()["error"]["code"])

    assert code("SPY") == "INVALID_PARAMETER" and code(",") == "INVALID_PARAMETER"
    assert code("^NOPE") == "ASSET_NOT_FOUND"
    assert client.get("/api/v1/market/%5ENSEI/ohlcv").status_code == 200  # the price chart


def test_no_indices_yet(client: TestClient) -> None:
    body = client.get("/api/v1/indices").json()
    assert body["indices"] == [] and body["missing"] == get_config().indices


def test_indices_do_not_change_the_universe(client: TestClient, folder: Path) -> None:
    _ingest(folder, ["SPY"])
    overview = client.get("/api/v1/overview").json()
    with get_sessionmaker()() as s:
        before = fingerprint(s)
    _ingest(folder, ["^NSEI", "^NDX"])
    with get_sessionmaker()() as s:
        assert fingerprint(s) == before
        assert list(all_bars(s)) == ["SPY"]
    after = client.get("/api/v1/overview").json()
    for key in ("universe_size", "data_as_of", "data_quality"):
        assert after[key] == overview[key]
    assert client.get("/api/v1/health").json()["data_as_of"] == overview["data_as_of"]


def test_indices_are_refused_where_trading_is_assumed(client: TestClient, folder: Path) -> None:
    _ingest(folder, ["SPY", "^NSEI"])
    position = {"symbol": "^NSEI", "quantity": 1, "entry_price": 100}
    backtest = {"symbols": ["^NSEI"], "start": "2022-06-01", "end": "2023-12-29"}
    for r in (
        *(
            client.get(f"/api/v1/{p}")
            for p in (
                "predictions/%5ENSEI",
                "predictions/%5ENSEI/history",
                "signals/%5ENSEI",
                "risk/%5ENSEI",
                "anomalies/%5ENSEI",
            )
        ),
        client.post("/api/v1/risk/portfolio", json={"equity": 1000, "positions": [position]}),
        client.post("/api/v1/backtests", json=backtest),
    ):
        assert r.json()["error"]["code"] == "INVALID_PARAMETER", r.text
        assert "market index" in r.json()["error"]["message"]


def test_indices_never_enter_a_snapshot(tmp_db_path: Path, folder: Path, tmp_path: Path) -> None:
    from app.database.init_db import init_db

    init_db()
    root = tmp_path / "snaps"
    only = _ingest(folder, ["^NSEI"], root)
    assert only.ok and only.snapshot_dir is None and not root.exists()
    mixed = _ingest(folder, ["SPY", "^NSEI"], root)
    assert mixed.snapshot_dir is not None and len(mixed.ok) == 2
    assert list(verify_snapshot(mixed.snapshot_dir)["files"]) == ["SPY"]
