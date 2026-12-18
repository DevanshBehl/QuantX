"""Dated, hashed data snapshots (plan §9.1, reproducibility).

Layout of one snapshot folder (readable back with CsvProvider):

    <root>/<YYYY-MM-DD>/
        SPY.csv, AAPL.csv, ...   cleaned bars: date, open, high, low, close, volume, quality_flags
        assets.json              asset metadata per symbol
        manifest.json            provider, adjustment mode, per-file SHA-256, combined hash

The combined `snapshot_sha256` identifies the exact data a model or backtest used; it is stored
with every model version and backtest run. Re-ingesting on the same day updates the folder in
place (changed files get new hashes, so the combined hash changes too).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from app.core.exceptions import SnapshotInvalid
from app.data.types import AssetInfo

MANIFEST = "manifest.json"
ASSETS = "assets.json"
SNAPSHOT_COLUMNS = ("date", "open", "high", "low", "close", "volume", "quality_flags")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def combined_hash(files: dict[str, dict[str, Any]]) -> str:
    """Order-independent hash over (symbol, file hash) pairs."""
    lines = "\n".join(f"{sym}:{files[sym]['sha256']}" for sym in sorted(files))
    return hashlib.sha256(lines.encode()).hexdigest()


def write_snapshot(
    root: Path,
    bars: dict[str, pd.DataFrame],
    assets: dict[str, AssetInfo],
    provider: str,
    adj_mode: str,
    snapshot_date: date | None = None,
) -> tuple[Path, dict[str, Any]]:
    """Write (or update) the snapshot for `snapshot_date`. Returns (folder, manifest)."""
    folder = root / (snapshot_date or date.today()).isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    manifest = _read_json(folder / MANIFEST) or {
        "provider": provider,
        "adj_mode": adj_mode,
        "interval": "1d",
        "files": {},
    }
    if (manifest["provider"], manifest["adj_mode"]) != (provider, adj_mode):
        raise SnapshotInvalid(
            "Refusing to mix providers or adjustment modes in one snapshot.",
            {"existing": [manifest["provider"], manifest["adj_mode"]], "new": [provider, adj_mode]},
        )
    asset_meta: dict[str, Any] = _read_json(folder / ASSETS) or {}

    for symbol, df in bars.items():
        path = folder / f"{symbol}.csv"
        out = df.loc[:, list(SNAPSHOT_COLUMNS)].copy()
        out["date"] = pd.to_datetime(out["date"]).dt.strftime("%Y-%m-%d")
        # Default float formatting is round-trip exact, so re-reading gives identical values.
        out.to_csv(path, index=False, lineterminator="\n")
        manifest["files"][symbol] = {
            "file": path.name,
            "sha256": sha256_file(path),
            "rows": len(out),
            "first_date": out["date"].iloc[0] if len(out) else None,
            "last_date": out["date"].iloc[-1] if len(out) else None,
        }
        info = assets[symbol]
        asset_meta[symbol] = {k: v for k, v in asdict(info).items() if k != "symbol"}

    manifest["snapshot_date"] = folder.name
    manifest["updated_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    manifest["snapshot_sha256"] = combined_hash(manifest["files"])
    _write_json(folder / ASSETS, dict(sorted(asset_meta.items())))
    _write_json(folder / MANIFEST, manifest)
    return folder, manifest


def verify_snapshot(folder: Path) -> dict[str, Any]:
    """Check every file against the manifest. Returns the manifest or raises SnapshotInvalid."""
    manifest: dict[str, Any] | None = _read_json(folder / MANIFEST)
    if manifest is None:
        raise SnapshotInvalid(f"No {MANIFEST} in {folder}.")
    problems: dict[str, str] = {}
    for symbol, entry in manifest["files"].items():
        path = folder / entry["file"]
        if not path.exists():
            problems[symbol] = "missing file"
        elif sha256_file(path) != entry["sha256"]:
            problems[symbol] = "hash mismatch (file changed after the snapshot was written)"
    if combined_hash(manifest["files"]) != manifest["snapshot_sha256"]:
        problems["*"] = "combined hash does not match the file list"
    if problems:
        raise SnapshotInvalid(f"Snapshot {folder.name} failed verification.", problems)
    return manifest


def latest_snapshot(root: Path) -> Path | None:
    folders = sorted(p for p in root.glob("????-??-??") if (p / MANIFEST).exists())
    return folders[-1] if folders else None


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text()) if path.exists() else None


def _write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2, default=str) + "\n")
