"""Bring any provider's frame into the canonical OHLCV shape (before cleaning)."""

from __future__ import annotations

from dataclasses import replace

import pandas as pd

from app.core.exceptions import ProviderError
from app.data.types import OHLCV_COLUMNS, PRICE_COLUMNS, AssetInfo

# Yahoo quotes some markets in a hundredth of the currency
_MINOR_UNITS = {"GBp": "GBP", "GBX": "GBP", "ZAc": "ZAR", "ILA": "ILS"}

_ALIASES = {
    "date": "date",
    "datetime": "date",
    "timestamp": "date",
    "open": "open",
    "high": "high",
    "low": "low",
    "close": "close",
    "adj close": "adj_close",
    "volume": "volume",
}


def to_canonical(raw: pd.DataFrame) -> pd.DataFrame:
    """Return a frame with exactly OHLCV_COLUMNS, `date` as a timezone-naive day.

    Accepts a date/datetime index or a date column, any column capitalization, and extra
    columns (dropped). Timezone-aware timestamps keep their *local* calendar date: a daily
    bar stamped 2024-01-02 00:00 America/New_York is the 2024-01-02 session, and converting
    it to UTC first would not change that, but converting e.g. Asia/Tokyo bars would.
    Values are coerced to float; unparseable values become NaN and are handled by cleaning.
    """
    df = raw.copy()
    if "date" not in {str(c).lower() for c in df.columns}:
        df = df.rename_axis("date").reset_index()
    df.columns = [_ALIASES.get(str(c).strip().lower(), str(c).strip().lower()) for c in df.columns]

    missing = [c for c in OHLCV_COLUMNS if c not in df.columns]
    if missing:
        raise ProviderError(f"Provider data is missing columns: {missing}", {"missing": missing})

    dates = df["date"]
    if not isinstance(dates.dtype, pd.DatetimeTZDtype):
        dates = pd.to_datetime(dates, errors="coerce")
    else:
        dates = dates.dt.tz_localize(None)  # keep the exchange-local wall-clock date
    out = pd.DataFrame({"date": dates.dt.normalize()})
    for col in OHLCV_COLUMNS[1:]:
        out[col] = pd.to_numeric(df[col], errors="coerce").astype("float64")
    out = out.dropna(subset=["date"])
    return out.sort_values("date", kind="stable").reset_index(drop=True)


def to_major_unit(bars: pd.DataFrame, info: AssetInfo) -> tuple[pd.DataFrame, AssetInfo]:
    """Prices in pence (GBp) and similar units → pounds, so that amounts of money are right."""
    major = _MINOR_UNITS.get(info.currency or "")
    if major is None:
        return bars, info
    out = bars.copy()
    out[list(PRICE_COLUMNS)] = out[list(PRICE_COLUMNS)] / 100
    return out, replace(info, currency=major)
