from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from app.core.exceptions import SnapshotInvalid
from app.data.cleaning import clean_bars
from app.data.csv_provider import CsvProvider
from app.data.snapshot import latest_snapshot, verify_snapshot, write_snapshot
from app.data.types import AssetInfo
from tests.helpers import make_bars

DAY = date(2026, 12, 18)


def _cleaned(seed: int = 0) -> pd.DataFrame:
    return clean_bars(make_bars(40, seed=seed), "equity", cutoff=DAY).bars


def _write(root: Path, frames: dict[str, pd.DataFrame], **kw):  # type: ignore[no-untyped-def]
    infos = {s: AssetInfo(s, "equity", name=f"{s} Inc") for s in frames}
    return write_snapshot(
        root,
        frames,
        infos,
        kw.get("provider", "yfinance"),
        kw.get("adj_mode", "auto_adjust"),
        snapshot_date=DAY,
    )


def test_roundtrip_is_exact_and_verifiable(tmp_path: Path) -> None:
    bars = _cleaned()
    folder, manifest = _write(tmp_path, {"AAA": bars})
    assert folder.name == "2026-12-18"
    assert verify_snapshot(folder)["snapshot_sha256"] == manifest["snapshot_sha256"]

    p = CsvProvider(folder)  # snapshots are readable as a CSV source
    back = p.fetch_ohlcv("AAA", date(2000, 1, 1))
    pd.testing.assert_frame_equal(back, bars.drop(columns="quality_flags"))
    assert p.adj_mode == "auto_adjust"
    assert p.get_asset_info("AAA").name == "AAA Inc"


def test_same_data_gives_same_hash(tmp_path: Path) -> None:
    _, m1 = _write(tmp_path / "a", {"AAA": _cleaned(), "BBB": _cleaned(1)})
    _, m2 = _write(tmp_path / "b", {"BBB": _cleaned(1), "AAA": _cleaned()})
    assert m1["snapshot_sha256"] == m2["snapshot_sha256"]


def test_tampering_is_detected(tmp_path: Path) -> None:
    folder, _ = _write(tmp_path, {"AAA": _cleaned()})
    csv = folder / "AAA.csv"
    csv.write_text(csv.read_text().replace(",", ";", 1))
    with pytest.raises(SnapshotInvalid) as exc:
        verify_snapshot(folder)
    assert "AAA" in exc.value.details


def test_missing_file_is_detected(tmp_path: Path) -> None:
    folder, _ = _write(tmp_path, {"AAA": _cleaned()})
    (folder / "AAA.csv").unlink()
    with pytest.raises(SnapshotInvalid):
        verify_snapshot(folder)


def test_same_day_update_merges_and_rehashes(tmp_path: Path) -> None:
    folder, m1 = _write(tmp_path, {"AAA": _cleaned()})
    _, m2 = _write(tmp_path, {"BBB": _cleaned(1)})
    assert set(m2["files"]) == {"AAA", "BBB"}
    assert m2["snapshot_sha256"] != m1["snapshot_sha256"]
    verify_snapshot(folder)


def test_refuses_to_mix_adjustment_modes(tmp_path: Path) -> None:
    _write(tmp_path, {"AAA": _cleaned()})
    with pytest.raises(SnapshotInvalid):
        _write(tmp_path, {"BBB": _cleaned(1)}, adj_mode="raw")


def test_latest_snapshot(tmp_path: Path) -> None:
    assert latest_snapshot(tmp_path) is None
    for d in ("2026-01-05", "2026-03-01"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "manifest.json").write_text("{}")
    (tmp_path / "2026-06-01").mkdir()  # no manifest: incomplete, ignored
    assert latest_snapshot(tmp_path) == tmp_path / "2026-03-01"


def test_loader_reads_verified_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core import config
    from app.data.loader import load_snapshot

    bars = _cleaned()
    folder, manifest = _write(tmp_path, {"AAA": bars, "BBB": _cleaned(1)})
    data = load_snapshot(folder, ["AAA"])
    assert data.sha256 == manifest["snapshot_sha256"]
    assert list(data.bars) == ["AAA"] and data.asset_type("AAA") == "equity"
    pd.testing.assert_frame_equal(data.bars["AAA"], bars.reset_index(drop=True))

    monkeypatch.setenv("QUANTX_SNAPSHOT_DIR", str(tmp_path))
    config.get_settings.cache_clear()
    try:
        assert set(load_snapshot().bars) == {"AAA", "BBB"}  # newest snapshot by default
        with pytest.raises(SnapshotInvalid, match="not in snapshot"):
            load_snapshot(folder, ["ZZZ"])
        (folder / "BBB.csv").write_text("tampered\n")
        with pytest.raises(SnapshotInvalid):
            load_snapshot(folder)
        monkeypatch.setenv("QUANTX_SNAPSHOT_DIR", str(tmp_path / "empty"))
        config.get_settings.cache_clear()
        with pytest.raises(SnapshotInvalid, match="No snapshot"):
            load_snapshot()
    finally:
        config.get_settings.cache_clear()
