"""Load bars from a verified snapshot: the entry point for research, training and backtests.

Reading a snapshot instead of the live database means a result can always be traced to, and
reproduced from, one exact dataset (its `snapshot_sha256`).
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from app.core.config import get_settings
from app.core.exceptions import SnapshotInvalid
from app.data.snapshot import SNAPSHOT_COLUMNS, latest_snapshot, verify_snapshot


@dataclass
class SnapshotData:
    folder: Path
    sha256: str
    manifest: dict[str, Any]
    assets: dict[str, dict[str, Any]]
    bars: dict[str, pd.DataFrame] = field(default_factory=dict)

    def asset_type(self, symbol: str) -> str:
        return str(self.assets.get(symbol, {}).get("asset_type", "equity"))

    def timezone(self, symbol: str) -> str | None:
        tz = self.assets.get(symbol, {}).get("timezone")
        return str(tz) if tz else None


def load_snapshot(
    folder: Path | str | None = None, symbols: Iterable[str] | None = None
) -> SnapshotData:
    """Verify the snapshot's hashes, then load each symbol's bars (sorted, `date` as Timestamp).

    `folder` defaults to the newest snapshot under QUANTX_SNAPSHOT_DIR.
    """
    if folder is None:
        root = get_settings().quantx_snapshot_dir
        found = latest_snapshot(root)
        if found is None:
            raise SnapshotInvalid(f"No snapshot found under {root}. Run scripts/ingest.py first.")
        folder = found
    folder = Path(folder)
    manifest = verify_snapshot(folder)
    assets_path = folder / "assets.json"
    assets = json.loads(assets_path.read_text()) if assets_path.exists() else {}
    wanted = list(symbols) if symbols is not None else sorted(manifest["files"])
    missing = [s for s in wanted if s not in manifest["files"]]
    if missing:
        raise SnapshotInvalid(f"Symbols not in snapshot {folder.name}: {missing}")

    data = SnapshotData(folder, manifest["snapshot_sha256"], manifest, assets)
    for symbol in wanted:
        df = pd.read_csv(folder / manifest["files"][symbol]["file"], parse_dates=["date"])
        data.bars[symbol] = df.loc[:, list(SNAPSHOT_COLUMNS)]
    return data
