"""Ingestion end to end against a temporary database, using CSV and fake providers."""

from __future__ import annotations

import importlib.util
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import REPO_ROOT
from app.core.exceptions import ProviderError
from app.data.csv_provider import CsvProvider
from app.data.snapshot import verify_snapshot
from app.data.types import AssetInfo
from app.database.models import Asset, DataQualityReport, OhlcvBar
from app.database.repositories.market import load_bars
from app.services.ingest_service import ingest
from tests.helpers import make_bars, write_csv_dir

START, NOW = date(2024, 1, 1), datetime(2026, 12, 18, 23, 0, tzinfo=UTC)


@pytest.fixture
def factory(engine: Engine) -> Callable[[], Session]:
    return sessionmaker(bind=engine)


@pytest.fixture
def csv_dir(tmp_path: Path) -> Path:
    bad = make_bars(50, seed=2)
    bad.loc[5, "close"] = np.nan  # rejected
    bad.loc[6, "high"] = 0.01  # rejected
    bad.loc[7, "volume"] = 0  # flagged
    write_csv_dir(
        tmp_path / "csv",
        {"AAA": make_bars(50), "BTC-USD": make_bars(80, freq="D", seed=1), "BAD": bad},
    )
    return tmp_path / "csv"


def _count(session: Session, model: type) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def test_ingest_stores_bars_reports_and_snapshot(
    factory: Callable[[], Session], csv_dir: Path, tmp_path: Path
) -> None:
    res = ingest(
        factory,
        CsvProvider(csv_dir),
        ["AAA", "btc-usd", "BAD"],
        START,
        snapshot_root=tmp_path / "snaps",
        now=NOW,
    )
    assert [r.status for r in res.results] == ["ok", "ok", "ok"]
    assert res.snapshot_dir is not None
    verify_snapshot(res.snapshot_dir)

    with factory() as s:
        assert _count(s, OhlcvBar) == 50 + 80 + 48
        btc = s.scalar(select(Asset).where(Asset.symbol == "BTC-USD"))
        assert btc is not None and btc.asset_type == "crypto"
        report = s.scalars(select(DataQualityReport).join(Asset).where(Asset.symbol == "BAD")).one()
        assert (report.rows_fetched, report.rows_stored, report.rejected) == (50, 48, 2)
        assert report.details is not None and report.details["zero_volume"] == 1
        assert report.snapshot_sha256 == res.snapshot_sha256
        flags = load_bars(s, "BAD")["quality_flags"]
        assert (flags != 0).sum() == 1


def test_rerun_is_idempotent(factory: Callable[[], Session], csv_dir: Path) -> None:
    provider = CsvProvider(csv_dir)
    ingest(factory, provider, ["AAA", "BAD"], START, now=NOW)
    with factory() as s:
        first = load_bars(s, "AAA")
        n_first = _count(s, OhlcvBar)
    ingest(factory, provider, ["AAA", "BAD"], START, now=NOW)
    with factory() as s:
        assert _count(s, OhlcvBar) == n_first
        pd.testing.assert_frame_equal(load_bars(s, "AAA"), first)
        assert _count(s, DataQualityReport) == 4, "one report per symbol per run"


def test_reingest_replaces_window_and_keeps_rows_outside(
    factory: Callable[[], Session], tmp_path: Path
) -> None:
    full = make_bars(40, start="2024-01-01")
    write_csv_dir(tmp_path / "v1", {"AAA": full})
    ingest(factory, CsvProvider(tmp_path / "v1"), ["AAA"], START, now=NOW)

    # Provider later rescales prices (e.g. a dividend adjustment) and serves a shorter history.
    rescaled = full.copy()
    rescaled[["open", "high", "low", "close"]] *= 0.9
    write_csv_dir(tmp_path / "v2", {"AAA": rescaled})
    window = date(2024, 2, 1)
    ingest(factory, CsvProvider(tmp_path / "v2"), ["AAA"], window, now=NOW)

    with factory() as s:
        bars = load_bars(s, "AAA").set_index("date")
    before = bars.index < pd.Timestamp(window)
    assert len(bars) == 40
    assert np.allclose(bars.loc[before, "close"], full.set_index("date").loc[before, "close"])
    assert np.allclose(bars.loc[~before, "close"], rescaled.set_index("date").loc[~before, "close"])


class FlakyProvider(CsvProvider):
    def fetch_ohlcv(self, symbol, start, end=None, interval="1d"):  # type: ignore[no-untyped-def]
        if symbol == "BAD":
            raise ProviderError("Yahoo is down")
        return super().fetch_ohlcv(symbol, start, end, interval)


def test_provider_failure_writes_nothing_for_that_symbol(
    factory: Callable[[], Session], csv_dir: Path
) -> None:
    res = ingest(factory, FlakyProvider(csv_dir), ["AAA", "BAD"], START, now=NOW)
    assert [(r.symbol, r.status) for r in res.results] == [("AAA", "ok"), ("BAD", "failed")]
    assert res.failed[0].error == "Yahoo is down"
    with factory() as s:
        assert s.scalar(select(Asset).where(Asset.symbol == "BAD")) is None
        assert _count(s, OhlcvBar) == 50


def test_symbol_with_no_valid_rows_fails(factory: Callable[[], Session], tmp_path: Path) -> None:
    junk = make_bars(5)
    junk["close"] = np.nan
    write_csv_dir(tmp_path / "j", {"JNK": junk})
    res = ingest(factory, CsvProvider(tmp_path / "j"), ["JNK"], START, now=NOW)
    assert res.failed and "No valid rows" in (res.failed[0].error or "")


def test_asset_metadata_is_filled_not_blanked(
    factory: Callable[[], Session], csv_dir: Path
) -> None:
    class Named(CsvProvider):
        def get_asset_info(self, symbol: str) -> AssetInfo:
            return AssetInfo(symbol, "equity", name="Alpha Corp", currency="USD")

    ingest(factory, Named(csv_dir), ["AAA"], START, now=NOW)
    ingest(factory, CsvProvider(csv_dir), ["AAA"], START, now=NOW)  # knows no name
    with factory() as s:
        a = s.scalars(select(Asset).where(Asset.symbol == "AAA")).one()
        assert (a.name, a.currency) == ("Alpha Corp", "USD")


def test_cli_ingests_from_csv(tmp_db_path: Path, csv_dir: Path) -> None:
    spec = importlib.util.spec_from_file_location("ingest_cli", REPO_ROOT / "scripts" / "ingest.py")
    assert spec and spec.loader
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    code = cli.main(["--provider", "csv", "--csv-dir", str(csv_dir), "--symbols", "AAA", "BAD"])
    assert code == 0
    assert tmp_db_path.exists()


def test_unfinished_session_is_not_stored(factory: Callable[[], Session], tmp_path: Path) -> None:
    bars = make_bars(10, start="2026-12-07")  # weekdays through 2026-12-18
    write_csv_dir(tmp_path / "live", {"AAA": bars, "BTC-USD": make_bars(12, "2026-12-07", "D")})
    during_us_session = datetime(2026, 12, 18, 20, 0, tzinfo=UTC)  # 15:00 in New York
    res = ingest(
        factory, CsvProvider(tmp_path / "live"), ["AAA", "BTC-USD"], START, now=during_us_session
    )
    aaa, btc = (r.stats for r in res.results)
    assert aaa and aaa.last_date == date(2026, 12, 17) and aaa.not_final == 1
    assert btc and btc.last_date == date(2026, 12, 17) and btc.not_final == 1
