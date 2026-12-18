"""Providers and normalization. Yahoo is mocked; the one real call is marked `network`."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from app.core.exceptions import AssetNotFound, InvalidParameter, ProviderError
from app.data import yfinance_provider
from app.data.csv_provider import CsvProvider
from app.data.normalize import to_canonical
from app.data.provider import (
    MarketDataProvider,
    get_provider,
    infer_asset_type,
    normalize_symbol,
)
from app.data.yfinance_provider import YFinanceProvider
from tests.helpers import make_bars, write_csv_dir

# ---------------------------------------------------------------- normalization


def _yahoo_frame(tz: str = "America/New_York") -> pd.DataFrame:
    """Shaped like yfinance's Ticker.history(): tz-aware index, capitalized columns."""
    df = make_bars(5, start="2024-01-02")
    idx = pd.DatetimeIndex(df["date"]).tz_localize(tz)
    return pd.DataFrame(
        {
            "Open": df["open"].to_numpy(),
            "High": df["high"].to_numpy(),
            "Low": df["low"].to_numpy(),
            "Close": df["close"].to_numpy(),
            "Volume": df["volume"].to_numpy(),
            "Dividends": 0.0,
        },
        index=idx.rename("Date"),
    )


@pytest.mark.parametrize("tz", ["America/New_York", "Asia/Tokyo", "UTC"])
def test_timezone_aware_index_keeps_local_calendar_date(tz: str) -> None:
    out = to_canonical(_yahoo_frame(tz))
    assert list(out.columns) == ["date", "open", "high", "low", "close", "volume"]
    assert out["date"].dt.tz is None
    assert out["date"].iloc[0] == pd.Timestamp("2024-01-02")


def test_normalize_coerces_bad_values_to_nan() -> None:
    raw = pd.DataFrame(
        {
            "Date": ["2024-01-02"],
            "Open": ["x"],
            "High": [2],
            "Low": [1],
            "Close": [1.5],
            "Volume": [10],
        }
    )
    assert to_canonical(raw)["open"].isna().all()


def test_normalize_rejects_missing_columns() -> None:
    with pytest.raises(ProviderError):
        to_canonical(pd.DataFrame({"date": ["2024-01-02"], "close": [1.0]}))


# ---------------------------------------------------------------- symbols & factory


@pytest.mark.parametrize(
    ("sym", "kind"),
    [("AAPL", "equity"), ("BTC-USD", "crypto"), ("^GSPC", "index"), ("BRK-B", "equity")],
)
def test_infer_asset_type(sym: str, kind: str) -> None:
    assert infer_asset_type(sym) == kind


def test_symbols_are_upper_cased_and_validated() -> None:
    assert normalize_symbol(" spy ") == "SPY"
    with pytest.raises(InvalidParameter):
        normalize_symbol("DROP TABLE;")


def test_factory(tmp_path: Path) -> None:
    assert isinstance(get_provider("yfinance"), MarketDataProvider)
    assert isinstance(get_provider("csv", str(tmp_path)), MarketDataProvider)
    with pytest.raises(InvalidParameter):
        get_provider("bloomberg")
    with pytest.raises(InvalidParameter):
        get_provider("csv")


# ---------------------------------------------------------------- yfinance (mocked)


class FakeTicker:
    calls: list[dict[str, Any]] = []
    failures_left = 0
    frame: pd.DataFrame = pd.DataFrame()
    info: Any = {}

    def __init__(self, symbol: str) -> None:
        self.symbol = symbol

    def history(self, **kwargs: Any) -> pd.DataFrame:
        FakeTicker.calls.append(kwargs)
        if FakeTicker.failures_left > 0:
            FakeTicker.failures_left -= 1
            raise ConnectionError("rate limited")
        return FakeTicker.frame


@pytest.fixture
def fake_yf(monkeypatch: pytest.MonkeyPatch) -> type[FakeTicker]:
    FakeTicker.calls, FakeTicker.failures_left = [], 0
    FakeTicker.frame, FakeTicker.info = _yahoo_frame(), {}
    monkeypatch.setattr(yfinance_provider.yf, "Ticker", FakeTicker)
    return FakeTicker


def _provider(sleeps: list[float] | None = None) -> YFinanceProvider:
    return YFinanceProvider(sleep=(sleeps.append if sleeps is not None else lambda s: None))


def test_yfinance_request_parameters(fake_yf: type[FakeTicker]) -> None:
    out = _provider().fetch_ohlcv("spy", date(2024, 1, 1), date(2024, 1, 31))
    call = fake_yf.calls[0]
    assert call["start"] == "2024-01-01"
    assert call["end"] == "2024-02-01", "our end is inclusive; Yahoo's is exclusive"
    assert call["auto_adjust"] is True and call["actions"] is False
    assert len(out) == 5 and "dividends" not in out.columns


def test_yfinance_retries_with_exponential_backoff(fake_yf: type[FakeTicker]) -> None:
    fake_yf.failures_left = 2
    sleeps: list[float] = []
    _provider(sleeps).fetch_ohlcv("SPY", date(2024, 1, 1))
    assert sleeps == [2.0, 4.0]


def test_yfinance_gives_up_with_provider_error(fake_yf: type[FakeTicker]) -> None:
    fake_yf.failures_left = 99
    with pytest.raises(ProviderError, match="after 3 attempts"):
        _provider().fetch_ohlcv("SPY", date(2024, 1, 1))


def test_yfinance_empty_result_is_an_error(fake_yf: type[FakeTicker]) -> None:
    fake_yf.frame = pd.DataFrame()
    with pytest.raises(ProviderError, match="No data"):
        _provider().fetch_ohlcv("NOPE", date(2024, 1, 1))


def test_yfinance_asset_info_mapping(fake_yf: type[FakeTicker]) -> None:
    fake_yf.info = {"quoteType": "ETF", "longName": "SPDR S&P 500", "currency": "USD"}
    info = _provider().get_asset_info("SPY")
    assert (info.asset_type, info.name, info.currency) == ("etf", "SPDR S&P 500", "USD")


def test_yfinance_asset_info_falls_back_to_inference(
    monkeypatch: pytest.MonkeyPatch, fake_yf: type[FakeTicker]
) -> None:
    def boom(self: FakeTicker) -> dict[str, Any]:
        raise ConnectionError("down")

    monkeypatch.setattr(FakeTicker, "info", property(boom))
    info = _provider().get_asset_info("ETH-USD")
    assert info.asset_type == "crypto" and info.name is None


@pytest.mark.network
def test_yfinance_real_download() -> None:
    df = YFinanceProvider().fetch_ohlcv("SPY", date(2024, 1, 2), date(2024, 1, 31))
    assert 15 <= len(df) <= 22


# ---------------------------------------------------------------- CSV


def test_csv_provider_reads_and_filters(tmp_path: Path) -> None:
    write_csv_dir(tmp_path, {"AAA": make_bars(30, start="2024-01-01")})
    df = CsvProvider(tmp_path).fetch_ohlcv("aaa", date(2024, 1, 10), date(2024, 1, 19))
    assert df["date"].min() >= pd.Timestamp("2024-01-10")
    assert df["date"].max() <= pd.Timestamp("2024-01-19")
    assert len(df) == 8


def test_csv_provider_metadata_and_errors(tmp_path: Path) -> None:
    write_csv_dir(tmp_path, {"AAA": make_bars(5)})
    (tmp_path / "assets.json").write_text(json.dumps({"AAA": {"asset_type": "etf", "name": "A"}}))
    p = CsvProvider(tmp_path)
    assert p.get_asset_info("AAA").asset_type == "etf"
    assert p.get_asset_info("BTC-USD").asset_type == "crypto"
    assert p.adj_mode == "unknown"
    with pytest.raises(AssetNotFound):
        p.fetch_ohlcv("ZZZ", date(2024, 1, 1))
    with pytest.raises(ProviderError):
        CsvProvider(tmp_path / "missing")
