"""Download, clean, snapshot and store daily bars.

Examples (run from the repository root):

    backend/.venv/bin/python scripts/ingest.py      # whole universe, dates from config
    backend/.venv/bin/python scripts/ingest.py --indices   # market indices (tracking only)
    backend/.venv/bin/python scripts/ingest.py --funds     # global index funds (experimental model)
    backend/.venv/bin/python scripts/ingest.py --currencies  # exchange rates
    backend/.venv/bin/python scripts/ingest.py --symbols SPY AAPL --start 2020-01-01
    backend/.venv/bin/python scripts/ingest.py --provider csv \
        --csv-dir ml/datasets/snapshots/2026-12-18

Exit code: 0 if every symbol succeeded, 2 if some failed, 1 on a fatal error.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.core.config import get_config, get_settings  # noqa: E402
from app.core.exceptions import QuantXError  # noqa: E402
from app.core.logging import configure_logging  # noqa: E402
from app.data.provider import MarketDataProvider, get_provider  # noqa: E402
from app.database.init_db import init_db  # noqa: E402
from app.database.session import get_sessionmaker  # noqa: E402
from app.services.fx_service import ingest_rates  # noqa: E402
from app.services.ingest_service import ingest  # noqa: E402


def ingest_currencies(provider: MarketDataProvider, currencies: list[str], start: date) -> int:
    results = ingest_rates(get_sessionmaker(), provider, currencies, start)
    for r in results:
        print(
            f"{r.currency}  FAILED  {r.error}"
            if r.error
            else f"{r.currency}  ok  {r.stored} rates, {r.dropped} dropped  {r.first} → {r.last}"
        )
    return 2 if any(r.error for r in results) else 0


def main(argv: list[str] | None = None) -> int:
    cfg = get_config()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    what = p.add_mutually_exclusive_group()
    what.add_argument("--symbols", nargs="+", help="default: config universe")
    what.add_argument(
        "--indices", action="store_true", help="the config's market indices instead (no snapshot)"
    )
    what.add_argument(
        "--funds", action="store_true", help="the config's global index funds (own snapshot folder)"
    )
    what.add_argument(
        "--currencies", action="store_true", help="exchange rates for the config's currencies"
    )
    p.add_argument("--start", type=date.fromisoformat, default=cfg.data.start)
    p.add_argument("--end", type=date.fromisoformat, default=cfg.data.end, help="inclusive")
    p.add_argument("--provider", choices=["yfinance", "csv"], default=cfg.data.provider)
    p.add_argument("--csv-dir", help="folder of <SYMBOL>.csv files (csv provider)")
    snap = p.add_mutually_exclusive_group()
    snap.add_argument("--snapshot", dest="snapshot", action="store_true", default=None)
    snap.add_argument("--no-snapshot", dest="snapshot", action="store_false")
    args = p.parse_args(argv)

    configure_logging("WARNING")
    # Snapshot by default only for network sources; CSV data is already on disk.
    take_snapshot = args.snapshot if args.snapshot is not None else args.provider != "csv"
    settings = get_settings()
    root = settings.quantx_snapshot_dir / ("funds" if args.funds else "")

    try:
        provider = get_provider(args.provider, args.csv_dir)
        init_db()
        if args.currencies:
            return ingest_currencies(provider, cfg.currencies, args.start)
        result = ingest(
            get_sessionmaker(),
            provider,
            args.symbols
            or (cfg.indices if args.indices else list(cfg.funds) if args.funds else cfg.universe),
            args.start,
            args.end,
            max_gap_days=cfg.data.max_gap_days,
            snapshot_root=root if take_snapshot else None,
            funds=cfg.funds if args.funds else (),
            on_progress=lambda i, n, s: print(f"[{i:>2}/{n}] {s:<10}", end="\r", flush=True),
        )
    except QuantXError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        return 1

    print(
        f"{'symbol':<10} {'status':<7} {'stored':>7} {'rej':>5} {'dup':>4} {'gaps':>4} "
        f"{'0vol':>5} {'xret':>4}  range / error"
    )
    for r in result.results:
        s = r.stats
        if r.status == "ok" and s:
            print(
                f"{r.symbol:<10} {'ok':<7} {r.rows_stored:>7} {s.rejected:>5} {s.duplicates:>4} "
                f"{s.gaps:>4} {s.zero_volume:>5} {s.extreme_returns:>4}  "
                f"{s.first_date} → {s.last_date}"
            )
        else:
            print(
                f"{r.symbol:<10} {'FAILED':<7} {'':>7} {'':>5} {'':>4} {'':>4} {'':>5} {'':>4}  "
                f"{r.error}"
            )
    print(f"\n{len(result.ok)} ok, {len(result.failed)} failed")
    if result.snapshot_dir:
        print(f"snapshot: {result.snapshot_dir}\nsha256:   {result.snapshot_sha256}")
    return 0 if not result.failed else 2


if __name__ == "__main__":
    sys.exit(main())
