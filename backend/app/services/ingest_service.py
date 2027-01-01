"""Ingestion use case: fetch → normalize → clean → snapshot → store (Module A pipeline).

Per symbol, the steps are:

1. fetch bars and metadata from the provider (network; may fail),
2. clean them in memory (no side effects yet). Bars are accepted only up to the asset's last
   *completed* session in its exchange's time zone, so an unfinished day is never stored,
3. after all symbols: write one dated snapshot of the cleaned data,
4. store each symbol in its own transaction: asset row, bars, quality report.

A provider failure for one symbol is recorded and the run continues; it never writes anything
for that symbol. A database failure rolls back only that symbol's transaction.

Market indices (^NSEI, …) and assets listed outside the US are stored but never written to the main
snapshot: training reads the newest snapshot, so they would end up in the modelling dataset. A run
given `funds` snapshots exactly those, in its own folder (`scripts/ingest.py --funds`).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import QuantXError
from app.data.cleaning import CleanResult, clean_bars
from app.data.normalize import to_major_unit
from app.data.provider import MarketDataProvider, normalize_symbol
from app.data.sessions import is_global, last_complete_session
from app.data.snapshot import write_snapshot
from app.data.types import AssetInfo, CleaningStats
from app.database.repositories import market

log = logging.getLogger(__name__)


@dataclass
class SymbolResult:
    symbol: str
    status: Literal["ok", "failed"]
    stats: CleaningStats | None = None
    rows_stored: int = 0
    error: str | None = None


@dataclass
class IngestResult:
    results: list[SymbolResult] = field(default_factory=list)
    snapshot_dir: Path | None = None
    snapshot_sha256: str | None = None

    @property
    def ok(self) -> list[SymbolResult]:
        return [r for r in self.results if r.status == "ok"]

    @property
    def failed(self) -> list[SymbolResult]:
        return [r for r in self.results if r.status == "failed"]


def ingest(
    session_factory: Callable[[], Session],
    provider: MarketDataProvider,
    symbols: Iterable[str],
    start: date,
    end: date | None = None,
    max_gap_days: int = 5,
    snapshot_root: Path | None = None,
    now: datetime | None = None,
    on_progress: Callable[[int, int, str], None] | None = None,
    funds: Iterable[str] = (),
) -> IngestResult:
    symbols = [normalize_symbol(s) for s in symbols]
    funds = set(funds)
    result = IngestResult()
    fetched: dict[str, tuple[AssetInfo, CleanResult]] = {}

    # 1–2. Fetch and clean everything first: nothing is written until data is in hand.
    for i, symbol in enumerate(symbols, 1):
        if on_progress:
            on_progress(i, len(symbols), symbol)
        try:
            raw = provider.fetch_ohlcv(symbol, start, end)
            info = provider.get_asset_info(symbol)
            raw, info = to_major_unit(raw, info)
            if symbol in funds:  # Yahoo calls many Indian ETFs equities
                info = replace(info, asset_type="etf")
            cutoff = last_complete_session(info.asset_type, info.timezone, now)
            cleaned = clean_bars(raw, info.asset_type, max_gap_days, cutoff)
        except QuantXError as exc:
            log.warning("ingest %s failed: %s", symbol, exc.message)
            result.results.append(SymbolResult(symbol, "failed", error=exc.message))
            continue
        if cleaned.stats.rows_out == 0:
            msg = f"No valid rows after cleaning ({cleaned.stats.rows_in} fetched)."
            result.results.append(SymbolResult(symbol, "failed", cleaned.stats, error=msg))
            continue
        fetched[symbol] = (info, cleaned)

    if not fetched:
        return result

    # 3. Snapshot the cleaned data so later experiments can be reproduced exactly.
    frozen = {
        s: v
        for s, v in fetched.items()
        if (s in funds if funds else not is_global(v[0].timezone)) and v[0].asset_type != "index"
    }
    if snapshot_root is not None and frozen:
        result.snapshot_dir, manifest = write_snapshot(
            snapshot_root,
            {s: c.bars for s, (_, c) in frozen.items()},
            {s: info for s, (info, _) in frozen.items()},
            provider=provider.name,
            adj_mode=provider.adj_mode,
            snapshot_date=(now or datetime.now()).date(),
        )
        result.snapshot_sha256 = manifest["snapshot_sha256"]

    # 4. Store, one transaction per symbol.
    for symbol, (info, cleaned) in fetched.items():
        session = session_factory()
        try:
            asset = market.upsert_asset(session, info)
            n = market.replace_bars(
                session, asset.id, cleaned.bars, start, end, provider.adj_mode, provider.name
            )
            sha = result.snapshot_sha256 if symbol in frozen else None
            market.add_quality_report(session, asset.id, cleaned.stats, sha)
            session.commit()
            result.results.append(SymbolResult(symbol, "ok", cleaned.stats, rows_stored=n))
        except SQLAlchemyError as exc:
            session.rollback()
            log.exception("storing %s failed", symbol)
            result.results.append(
                SymbolResult(symbol, "failed", cleaned.stats, error=f"Database error: {exc}")
            )
        finally:
            session.close()

    order = {s: i for i, s in enumerate(symbols)}
    result.results.sort(key=lambda r: order[r.symbol])
    return result
