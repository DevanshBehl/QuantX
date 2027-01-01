"""Market indices: summaries, comparison, and that they stay out of everything else."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.config import IndexAlertsConfig, get_config
from app.data.csv_provider import CsvProvider
from app.data.snapshot import verify_snapshot
from app.database.session import get_sessionmaker
from app.manipulation.index_moves import IndexMoves, index_moves, rarity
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


# ---------------------------------------------------------------- unusual moves


def _shock(bars: pd.DataFrame, at: int, size: float) -> pd.DataFrame:
    """Every price from bar `at` on is scaled: one jump of `size`, then the series goes on."""
    out = bars.copy()
    out.loc[at:, ["open", "high", "low", "close"]] *= 1 + size
    return out


CFG = IndexAlertsConfig()


def test_a_crash_is_one_alert_on_its_day() -> None:
    bars = _shock(make_bars(900, start="2015-01-01", seed=3), 800, -0.12)
    m = IndexMoves.fit({"^X": bars}, CFG, "2017-12-31")
    day = bars["date"].iloc[800].date()
    hit = [a for a in m.alerts() if a["episode"]["start"] <= day <= a["episode"]["end"]]
    assert len(hit) == 1, "the 1-day and 5-day signals of one crash are merged"
    a = hit[0]
    assert (a["date"], a["level"], a["kind"]) == (day, "EXTREME", "DAY_FALL")
    assert a["change_1d"] == pytest.approx(bars["close"].pct_change().iloc[800])
    assert a["percentile"] == 1 and "in one day" in a["explanation"]
    assert a in m.alerts("EXTREME")
    assert all(x["level"] == "EXTREME" for x in m.alerts("EXTREME"))


def test_volume_plays_no_part() -> None:
    bars = make_bars(300, seed=4)
    other = bars.assign(volume=0.0)
    other.loc[200, "volume"] = 1e12
    pd.testing.assert_frame_equal(index_moves(bars), index_moves(other))


def test_moves_use_no_future_data() -> None:
    bars = make_bars(300, seed=5)
    full = index_moves(bars)
    for cut in (80, 150, 299):
        pd.testing.assert_frame_equal(index_moves(bars.iloc[:cut]), full.iloc[:cut])


def test_moves_do_not_bridge_a_data_gap() -> None:
    from app.data.types import QualityFlag

    bars = _shock(make_bars(300, seed=6), 150, 0.5)
    bars["quality_flags"] = np.where(bars.index == 150, int(QualityFlag.AFTER_GAP), 0)
    row = index_moves(bars).iloc[150]
    assert pd.isna(row["change_1d"]) and pd.isna(row["z_star"])


def test_rarity_text() -> None:
    assert rarity(0.99) == "about 1 day in 100"
    assert rarity(1.0) == "fewer than 1 day in 2,000"


def test_alerts_endpoint(client: TestClient, tmp_path: Path) -> None:
    calm = make_bars(900, start="2017-01-02", seed=7, price=10_000)
    shocked = _shock(calm, 890, -0.15)
    write_csv_dir(tmp_path / "c", {"SPY": calm, "^NSEI": shocked, "^NDX": calm})
    r = client.get("/api/v1/indices/alerts")
    assert r.json()["error"]["code"] == "INSUFFICIENT_DATA"  # nothing stored yet
    ingest(
        get_sessionmaker(),
        CsvProvider(tmp_path / "c"),
        ["SPY", "^NSEI", "^NDX"],
        date(2017, 1, 1),
        now=NOW,
    )

    def alerts(**params: object) -> list[dict[str, object]]:
        return client.get("/api/v1/indices/alerts", params=params).json()["alerts"]  # type: ignore[no-any-return]

    day = str(shocked["date"].iloc[890].date())
    recent = alerts(min_level="extreme", lookback_days=30)
    assert [(a["symbol"], a["date"], a["level"]) for a in recent] == [("^NSEI", day, "EXTREME")]
    every = alerts(lookback_days=36_500)
    assert {a["symbol"] for a in every} <= {"^NSEI", "^NDX"}  # never SPY
    assert [a["date"] for a in every] == sorted((a["date"] for a in every), reverse=True)
    assert {a["symbol"] for a in alerts(symbol="^nsei", lookback_days=36_500)} == {"^NSEI"}
    bad = client.get("/api/v1/indices/alerts", params={"symbol": "SPY"}).json()
    assert bad["error"]["code"] == "INVALID_PARAMETER"
