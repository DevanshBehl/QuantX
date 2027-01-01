"""Exchange rates: cleaning, storage, conversion, mixed portfolios and index comparison."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import AppConfig, get_config
from app.core.exceptions import InsufficientData
from app.data import fx
from app.data.csv_provider import CsvProvider
from app.database.models import FxRate
from app.database.session import get_sessionmaker
from app.services.fx_service import conversion, ingest_rates, latest
from tests.helpers import make_bars, write_csv_dir
from tests.test_global_funds import NIFTY, _ingest

NOW = datetime(2026, 12, 18, 23, 0, tzinfo=UTC)
TODAY = pd.Timestamp("2030-01-01")


def rate_bars(rates: list[float], start: str = "2024-01-01") -> pd.DataFrame:
    days = pd.bdate_range(start, periods=len(rates))
    same = dict.fromkeys(("open", "high", "low", "close"), rates)
    return pd.DataFrame({"date": days, **same, "volume": 0.0})


def test_rates_are_dated_back_to_the_day_they_belong_to() -> None:
    bars = rate_bars([80, 81, 82, 83])  # Monday 1 January to Thursday
    good, dropped = fx.clean_rates(bars, TODAY)
    assert dropped == 0 and good.tolist() == [81, 82, 83]
    assert [str(d.date()) for d in good.index] == ["2024-01-01", "2024-01-02", "2024-01-03"]
    unfinished, _ = fx.clean_rates(bars, bars["date"].iloc[-1])
    assert unfinished.tolist() == [81, 82]  # today's bar still changes


def test_single_wrong_days_are_dropped_and_lasting_jumps_kept() -> None:
    spikes, dropped = fx.clean_rates(rate_bars([50, 50, 50, 52.5, 49.4, 52.5, 49.5, 49, 49]), TODAY)
    assert dropped == 2 and spikes.max() == 50
    jump, dropped = fx.clean_rates(rate_bars([0.67, 0.68, 0.69, 0.75, 0.76, 0.75, 0.75]), TODAY)
    assert dropped == 0 and len(jump) == 6
    newest, dropped = fx.clean_rates(rate_bars([50, 50, 50, 50, 55]), TODAY)
    assert dropped == 0 and newest.iloc[-1] == 55  # cannot be judged yet


def test_as_of_uses_the_latest_earlier_rate_but_not_an_old_one() -> None:
    rates = pd.Series([80.0, 81.0], index=pd.to_datetime(["2024-01-04", "2024-01-05"]))
    days = pd.to_datetime(["2024-01-03", "2024-01-04", "2024-01-07", "2024-01-12", "2024-01-13"])
    got = fx.as_of(rates, pd.DatetimeIndex(days)).tolist()
    assert np.isnan(got[0]) and got[1:4] == [80, 81, 81] and np.isnan(got[4])


def _store(session: Session, **rates: float) -> None:
    for day in pd.bdate_range("2023-12-01", "2026-12-18"):
        session.add_all(FxRate(currency=c, date=day.date(), per_usd=v) for c, v in rates.items())
    session.commit()


def test_conversion_between_any_two_currencies(session: Session) -> None:
    _store(session, INR=80, GBP=0.8)
    day = pd.DatetimeIndex(["2024-06-03"])
    assert conversion(session, "INR", "USD", day).iloc[0] == pytest.approx(1 / 80)
    assert conversion(session, "GBP", "INR", day).iloc[0] == pytest.approx(100)
    assert conversion(session, "INR", "INR", day).iloc[0] == 1
    with pytest.raises(InsufficientData, match="--currencies"):
        conversion(session, "EUR", "USD", day)


def test_ingest_replaces_rates_and_a_failure_keeps_them(tmp_db_path: Path, tmp_path: Path) -> None:
    from app.database.init_db import init_db

    init_db()
    write_csv_dir(tmp_path, {"INR=X": rate_bars([80, 81, 82, 83])})
    make = get_sessionmaker()
    for _ in range(2):  # running twice stores the same rows
        inr, eur = ingest_rates(make, CsvProvider(tmp_path), ["INR", "EUR"], date(2024, 1, 1), NOW)
        assert inr.stored == 3 and inr.error is None and eur.error
    with make() as s:
        assert latest(s) == {"INR": (date(2024, 1, 3), 83.0)}
    write_csv_dir(tmp_path, {"INR=X": rate_bars([82, 90, 91], start="2024-01-03")})
    ingest_rates(make, CsvProvider(tmp_path), ["INR"], date(2024, 1, 3), NOW)
    with make() as s:
        stored = {r.date.day: r.per_usd for r in s.query(FxRate).order_by(FxRate.date)}
    assert stored == {1: 81, 2: 82, 3: 90, 4: 91}  # earlier days are kept


@pytest.fixture
def market(client: TestClient, tmp_path: Path) -> TestClient:
    write_csv_dir(
        tmp_path / "csv",
        {
            "SPY": make_bars(500, start="2024-01-02"),
            NIFTY: make_bars(500, start="2024-01-02", seed=1, price=250),
        },
    )
    _ingest(tmp_path / "csv", ["SPY", NIFTY])
    with get_sessionmaker()() as s:
        _store(s, INR=80, GBP=0.8)
    return client


def _portfolio(client: TestClient, currency: str | None, **quantity: float) -> dict[str, Any]:
    names = {"spy": "SPY", "nifty": NIFTY}
    positions = [
        {"symbol": names[k], "quantity": q, "entry_price": 100} for k, q in quantity.items()
    ]
    body = {"equity": 100_000, "positions": positions, "currency": currency}
    return client.post("/api/v1/risk/portfolio", json=body).json()  # type: ignore[no-any-return]


def test_mixed_portfolio_is_converted(market: TestClient) -> None:
    out = _portfolio(market, None, spy=10, nifty=800)
    assert out["currency"] == "USD" and out["fx_as_of"] == "2026-12-18"
    rows = {r["symbol"]: r for r in out["exposure_by_asset"]}
    spy, nifty = rows["SPY"], rows[NIFTY]
    assert nifty["currency"] == "INR" and nifty["fx_rate"] == pytest.approx(1 / 80)
    assert nifty["value"] == pytest.approx(800 * nifty["last_price"] / 80)
    assert nifty["unrealized_pnl"] == pytest.approx(800 * (nifty["last_price"] - 100) / 80)
    assert out["market_value"] == pytest.approx(spy["value"] + nifty["value"])
    assert out["open_risk"] == pytest.approx(spy["risk_to_stop"] + nifty["risk_to_stop"])
    assert out["portfolio_vol"] > 0

    pounds = _portfolio(market, "GBP", spy=10, nifty=800)
    assert pounds["currency"] == "GBP"
    assert pounds["market_value"] == pytest.approx(out["market_value"] * 0.8)
    assert pounds["open_risk"] == pytest.approx(out["open_risk"] * 0.8)


def test_every_holding_is_valued_at_the_newest_rate(market: TestClient) -> None:
    """Prices can be older than the rates; `fx_as_of` must be the date that was really used."""
    with get_sessionmaker()() as s:
        s.get_one(FxRate, ("INR", date(2026, 12, 18))).per_usd = 100
        s.commit()
    out = _portfolio(market, "INR", spy=10, nifty=10)
    rates = {r["symbol"]: r["fx_rate"] for r in out["exposure_by_asset"]}
    assert rates == {"SPY": 100, NIFTY: 1} and out["fx_as_of"] == "2026-12-18"


def test_one_currency_needs_no_rates(market: TestClient) -> None:
    out = _portfolio(market, None, nifty=10)
    assert out["currency"] == "INR" and out["fx_as_of"] is None
    assert out["exposure_by_asset"][0]["fx_rate"] == 1
    assert _portfolio(market, "XYZ", nifty=10)["error"]["code"] == "INVALID_PARAMETER"


def test_currency_moves_count_towards_risk() -> None:
    from app.risk.portfolio import Holding, overview

    bars = make_bars(300)
    bars[["open", "high", "low", "close"]] = [100.0, 101.0, 99.0, 100.0]  # a price that never moves
    rate = pd.Series(np.linspace(1.0, 0.8, 300) + 0.01 * (np.arange(300) % 2))
    o = overview(100_000, [Holding("X", 500, 100, bars, "INR", 0.8, rate)], get_config().risk)
    assert o.portfolio_vol is not None and o.portfolio_vol > 0
    assert o.max_drawdown_1y is not None and o.max_drawdown_1y < -0.05
    assert o.exposure_by_asset[0]["unrealized_pnl"] == 0  # price change only


def test_currencies_endpoint(market: TestClient) -> None:
    body = market.get("/api/v1/currencies").json()
    assert body["currencies"][0] == {"code": "USD", "per_usd": 1, "as_of": None}
    assert {c["code"]: c["per_usd"] for c in body["currencies"]} == {
        "USD": 1,
        "INR": 80,
        "GBP": 0.8,
    }
    assert body["missing"] == ["EUR", "HKD", "JPY"]


def test_index_comparison_in_one_currency(client: TestClient, tmp_path: Path) -> None:
    from app.data.types import AssetInfo
    from app.services.ingest_service import ingest

    class Indices(CsvProvider):
        def get_asset_info(self, symbol: str) -> AssetInfo:
            own = {"^NSEI": ("INR", "Asia/Kolkata"), "^GSPC": ("USD", "America/New_York")}[symbol]
            return AssetInfo(symbol, "index", currency=own[0], timezone=own[1])

    write_csv_dir(
        tmp_path / "csv", {s: make_bars(300, start="2024-01-02") for s in ("^NSEI", "^GSPC")}
    )
    make = get_sessionmaker()
    ingest(make, Indices(tmp_path / "csv"), ["^NSEI", "^GSPC"], date(2024, 1, 1), now=NOW)
    with make() as s:  # the rupee halves in value on 1 July 2024
        for day in pd.bdate_range("2024-01-01", "2026-12-18"):
            rate = 80 if day < pd.Timestamp("2024-07-01") else 160
            s.add(FxRate(currency="INR", date=day.date(), per_usd=rate))
        s.commit()
    url = "/api/v1/indices/compare?symbols=^NSEI,^GSPC"
    own, usd = client.get(url).json(), client.get(url + "&currency=usd").json()
    assert own["currency"] is None and usd["currency"] == "USD"
    assert own["series"]["^NSEI"] == pytest.approx(own["series"]["^GSPC"])
    assert usd["series"]["^GSPC"] == pytest.approx(own["series"]["^GSPC"])
    assert usd["series"]["^NSEI"][-1] == pytest.approx(own["series"]["^NSEI"][-1] / 2)
    assert client.get(url + "&currency=XYZ").json()["error"]["code"] == "INVALID_PARAMETER"


def test_config_rejects_bad_currencies() -> None:
    raw = get_config().model_dump()
    for bad in (["USD"], ["inr"], ["INR", "INR"]):
        with pytest.raises(ValidationError):
            AppConfig.model_validate(raw | {"currencies": bad})
