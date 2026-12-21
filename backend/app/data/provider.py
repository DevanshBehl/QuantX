"""The provider interface. Downstream code depends only on this, never on a concrete source."""

from __future__ import annotations

import re
from datetime import date
from typing import Protocol, runtime_checkable

import pandas as pd

from app.core.constants import SYMBOL_PATTERN
from app.core.exceptions import InvalidParameter
from app.data.types import AssetInfo, AssetType

_SYMBOL_RE = re.compile(SYMBOL_PATTERN)


@runtime_checkable
class MarketDataProvider(Protocol):
    """A source of daily OHLCV bars.

    fetch_ohlcv returns the raw provider frame normalized to OHLCV_COLUMNS (date, open, high,
    low, close, volume). It does not clean: cleaning is one shared step for every provider,
    so that switching sources cannot change the rules. `end` is inclusive.
    """

    name: str

    @property
    def adj_mode(self) -> str:
        """Price adjustment: "auto_adjust" (split/dividend adjusted), "raw", or a CSV's record."""
        ...

    def fetch_ohlcv(
        self, symbol: str, start: date, end: date | None = None, interval: str = "1d"
    ) -> pd.DataFrame: ...

    def get_asset_info(self, symbol: str) -> AssetInfo: ...


def normalize_symbol(symbol: str) -> str:
    s = symbol.strip().upper()
    if not _SYMBOL_RE.match(s):
        raise InvalidParameter(f"Invalid symbol {symbol!r}.", {"symbol": symbol})
    return s


def infer_asset_type(symbol: str) -> AssetType:
    """Best guess from the ticker alone, used when the provider gives no metadata."""
    if symbol.startswith("^"):
        return "index"
    if re.search(r"-(USD|USDT|EUR|BTC)$", symbol):
        return "crypto"
    return "equity"


def get_provider(name: str, csv_dir: str | None = None) -> MarketDataProvider:
    """Factory used by the ingestion service and CLI."""
    if name == "yfinance":
        from app.data.yfinance_provider import YFinanceProvider

        return YFinanceProvider()
    if name == "csv":
        from app.data.csv_provider import CsvProvider

        if csv_dir is None:
            raise InvalidParameter("The csv provider needs a directory (csv_dir).")
        return CsvProvider(csv_dir)
    raise InvalidParameter(f"Unknown provider {name!r}.", {"provider": name})
