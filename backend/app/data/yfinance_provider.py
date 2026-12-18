"""Yahoo Finance through the unofficial `yfinance` package (primary provider, plan §9.1).

yfinance scrapes Yahoo endpoints that can change or rate-limit at any time. That is why every
call is retried with backoff, failures become ProviderError (HTTP 502) instead of partial data,
and training never reads from here directly: it reads from snapshots.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import pandas as pd
import yfinance as yf

from app.core.exceptions import ProviderError
from app.data.normalize import to_canonical
from app.data.provider import infer_asset_type, normalize_symbol
from app.data.types import AssetInfo, AssetType

log = logging.getLogger(__name__)

_QUOTE_TYPES: dict[str, AssetType] = {
    "EQUITY": "equity",
    "ETF": "etf",
    "MUTUALFUND": "etf",
    "CRYPTOCURRENCY": "crypto",
    "INDEX": "index",
}


class YFinanceProvider:
    name = "yfinance"

    def __init__(
        self,
        auto_adjust: bool = True,
        timeout: float = 20.0,
        retries: int = 3,
        backoff: float = 2.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.auto_adjust = auto_adjust
        self.timeout = timeout
        self.retries = retries
        self.backoff = backoff
        self._sleep = sleep

    @property
    def adj_mode(self) -> str:
        return "auto_adjust" if self.auto_adjust else "raw"

    def fetch_ohlcv(
        self, symbol: str, start: date, end: date | None = None, interval: str = "1d"
    ) -> pd.DataFrame:
        symbol = normalize_symbol(symbol)
        # Yahoo's `end` is exclusive; ours is inclusive.
        end_excl = (end or date.today()) + timedelta(days=1)

        def call() -> pd.DataFrame:
            return yf.Ticker(symbol).history(
                start=start.isoformat(),
                end=end_excl.isoformat(),
                interval=interval,
                auto_adjust=self.auto_adjust,
                actions=False,
                raise_errors=True,
                timeout=self.timeout,
            )

        raw = self._with_retries(call, symbol)
        if raw is None or raw.empty:
            raise ProviderError(f"No data returned for {symbol}.", {"symbol": symbol})
        return to_canonical(raw)

    def get_asset_info(self, symbol: str) -> AssetInfo:
        symbol = normalize_symbol(symbol)
        try:
            info: dict[str, Any] = self._with_retries(lambda: yf.Ticker(symbol).info, symbol) or {}
        except ProviderError:
            log.warning("asset info unavailable for %s; inferring from the ticker", symbol)
            info = {}
        return AssetInfo(
            symbol=symbol,
            asset_type=_QUOTE_TYPES.get(str(info.get("quoteType", "")).upper())
            or infer_asset_type(symbol),
            name=info.get("longName") or info.get("shortName"),
            exchange=info.get("exchange"),
            currency=info.get("currency"),
            timezone=info.get("exchangeTimezoneName"),
        )

    def _with_retries(self, fn: Callable[[], Any], symbol: str) -> Any:
        last: Exception | None = None
        for attempt in range(self.retries):
            try:
                return fn()
            except Exception as exc:  # yfinance raises many unrelated types
                last = exc
                if attempt < self.retries - 1:
                    wait = self.backoff * 2**attempt
                    log.warning("yfinance %s failed (%s); retry in %.1fs", symbol, exc, wait)
                    self._sleep(wait)
        raise ProviderError(
            f"Yahoo Finance request for {symbol} failed after {self.retries} attempts: {last}",
            {"symbol": symbol},
        )
