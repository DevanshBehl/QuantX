"""Measure the plan's performance targets (plan §6) on the real database; write docs/performance.md.

    backend/.venv/bin/python scripts/benchmark.py

Targets: cached API reads < 300 ms (p95), single-asset prediction < 1 s, a 10-year single-asset
backtest < 10 s, a full universe scan < 60 s. Everything is read-only: no backtest run is
stored. The 10-year backtest uses mechanical signals (BUY every 5th day) on the development
period, so no locked test-period result is produced or looked at.
"""

from __future__ import annotations

import platform
import statistics
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import pandas as pd  # noqa: E402
from app.backtesting.engine import Settings, run  # noqa: E402
from app.core.config import get_config, get_settings  # noqa: E402
from app.core.logging import configure_logging  # noqa: E402
from app.database.repositories.market import load_bars  # noqa: E402
from app.database.session import get_sessionmaker  # noqa: E402
from app.decision.engine import Thresholds  # noqa: E402
from app.main import create_app  # noqa: E402
from app.prediction.wf_store import load_run  # noqa: E402
from app.services import anomaly_service, live_service  # noqa: E402
from app.services.backtest_service import Spec, run_backtest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

REPORT = ROOT / "docs" / "performance.md"
API = "/api/v1"
CACHED_READS = [
    "/health",
    "/assets",
    "/market/SPY/ohlcv",
    "/analysis/SPY/indicators",
    "/data/quality/SPY",
    "/anomalies/SPY",
    "/anomalies/scan",
    "/predictions/SPY",
    "/predictions/SPY/history",
    "/signals/SPY",
    "/signals",
    "/risk/SPY",
    "/models",
    "/overview",
    "/backtests",
]
REPEATS = 20


def timed(fn: Callable[[], Any]) -> float:
    t = time.perf_counter()
    fn()
    return time.perf_counter() - t


def ok(c: TestClient, path: str) -> None:
    r = c.get(API + path)
    assert r.status_code == 200, (path, r.status_code, r.text[:200])


def p95(xs: list[float]) -> float:
    return sorted(xs)[max(0, round(0.95 * len(xs)) - 1)]


def main() -> int:
    configure_logging("WARNING")
    cfg = get_config()
    live_service.clear_cache()
    anomaly_service.clear_cache()
    c = TestClient(create_app())
    rows: list[tuple[str, str, str, str]] = []  # what, measured, target, verdict

    def add(what: str, seconds: float, target: float, note: str = "") -> None:
        verdict = "met" if seconds < target else "**missed**"
        shown = f"{seconds * 1000:.0f} ms" if seconds < 1 else f"{seconds:.1f} s"
        tgt = f"< {target * 1000:.0f} ms" if target < 1 else f"< {target:.0f} s"
        rows.append((what + (f" ({note})" if note else ""), shown, tgt, verdict))

    # cold starts: the universe scans that fill the caches
    add(
        "Full universe anomaly scan, cold",
        timed(lambda: ok(c, "/anomalies/scan")),
        60,
        "fits the detector, scores 26 assets",
    )
    add(
        "Full universe signals, cold",
        timed(lambda: ok(c, "/signals")),
        60,
        "builds the dataset, predicts and decides for 26 assets",
    )

    # single-asset prediction once the dataset is cached
    pred = [timed(lambda: ok(c, "/predictions/AAPL")) for _ in range(REPEATS)]
    add("Single-asset prediction, p95", p95(pred), 1)

    # cached reads
    reads: dict[str, list[float]] = {}
    for path in CACHED_READS:
        ok(c, path)  # warm
        reads[path] = [timed(lambda p=path: ok(c, p)) for _ in range(REPEATS)]
    for path, xs in reads.items():
        add(f"`GET {path}`, p95 of {REPEATS}", p95(xs), 0.3)

    # 10-year single-asset backtest (engine only, mechanical signals, development period)
    with get_sessionmaker()() as s:
        spy = load_bars(s, "SPY")
    start, end = pd.Timestamp("2012-07-01"), pd.Timestamp(cfg.splits.calib_end)
    days = spy.loc[spy["date"].between(start, end), "date"]
    sig = pd.DataFrame({"symbol": "SPY", "date": days.iloc[::5].to_numpy(), "decision": "BUY"})
    settings = Settings.from_config(cfg)
    add(
        "10-year single-asset backtest, engine",
        timed(lambda: run({"SPY": spy}, sig, settings, {"SPY": "etf"}, start, end)),
        10,
        f"SPY {start.date()} → {end.date()}, {len(sig)} BUY signals",
    )

    # the same asset through the full service (walk-forward signals + statistics), like the API
    preds, meta = load_run(root=get_settings().quantx_artifact_dir)
    first = pd.Timestamp(preds["date"].min())
    thresholds = Thresholds.from_config(cfg.decision)
    spec = Spec(["SPY"], first.date(), end.date(), settings, thresholds, False, random_seeds=20)
    add(
        "Single-asset backtest with statistics",
        timed(lambda: run_backtest({"SPY": spy}, {"SPY": "etf"}, preds, meta, None, spec, cfg)),
        10,
        f"walk-forward signals {first.date()} → {end.date()}, bootstrap, costs, 20 random seeds",
    )

    lines = [
        "# Performance",
        "",
        "Generated by `scripts/benchmark.py`. Do not edit by hand.",
        "",
        f"Measured on {platform.platform()} ({platform.machine()}), Python "
        f"{platform.python_version()}, in-process (FastAPI TestClient, no network), against the "
        'real database. "Cold" calls fill the in-memory caches; later reads use them, which is '
        'what the plan\'s "cached API reads" target refers to.',
        "",
        "| Measurement | Result | Target (plan §6) | |",
        "|---|---|---|---|",
        *[f"| {w} | {m} | {t} | {v} |" for w, m, t, v in rows],
        "",
        f"Median of the cached reads: "
        f"{statistics.median([x for xs in reads.values() for x in xs]) * 1000:.0f} ms.",
        "",
    ]
    REPORT.write_text("\n".join(lines))
    print("\n".join(lines))
    missed = [r for r in rows if r[3] != "met"]
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
