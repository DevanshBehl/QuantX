"""Shared types for Module A (market data ingestion)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import IntFlag
from typing import Final, Literal

AssetType = Literal["equity", "etf", "crypto", "index"]

# The canonical OHLCV frame every provider returns: one row per bar, sorted by date.
OHLCV_COLUMNS: Final = ("date", "open", "high", "low", "close", "volume")
PRICE_COLUMNS: Final = ("open", "high", "low", "close")


class QualityFlag(IntFlag):
    """Bitmask stored in ohlcv_bars.quality_flags. A row can carry several flags.

    Flags mark rows that are kept but deserve care downstream. Rows that break hard rules
    (bad OHLC, missing prices, future dates) are rejected instead and never stored.
    """

    NONE = 0
    ZERO_VOLUME = 1  # traded day with volume 0: excluded from volume baselines
    EXTREME_RETURN = 2  # |log return| above the review threshold: kept, could be a real event
    AFTER_GAP = 4  # first bar after a calendar gap longer than max_gap_days


@dataclass(frozen=True)
class AssetInfo:
    symbol: str
    asset_type: AssetType
    name: str | None = None
    exchange: str | None = None
    currency: str | None = None
    timezone: str | None = None


@dataclass
class CleaningStats:
    """Counts reported per asset and per ingestion run (data_quality_reports)."""

    rows_in: int = 0
    duplicates: int = 0
    missing_close: int = 0
    missing_ohl: int = 0
    invalid_ohlc: int = 0
    scale_glitch: int = 0  # a few bars quoted at a wrong scale (e.g. 1/10 around a split)
    not_final: int = 0  # dated after the last completed session (unfinished day or future)
    zero_volume: int = 0
    extreme_returns: int = 0
    gaps: int = 0
    rows_out: int = 0
    first_date: date | None = None
    last_date: date | None = None
    gap_ranges: list[tuple[date, date]] = field(default_factory=list)

    @property
    def rejected(self) -> int:
        return (
            self.missing_close
            + self.missing_ohl
            + self.invalid_ohlc
            + self.scale_glitch
            + self.not_final
        )
