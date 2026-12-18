"""Reads bars from local CSV files: <dir>/<SYMBOL>.csv.

Three uses: offline development, test fixtures, and replaying a snapshot (snapshot folders
use the same layout, so `CsvProvider(snapshot_dir)` reads one back).
Asset metadata comes from an optional <dir>/assets.json ({"SPY": {"asset_type": "etf", ...}}),
otherwise it is inferred from the ticker.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pandas as pd

from app.core.exceptions import AssetNotFound, ProviderError
from app.data.normalize import to_canonical
from app.data.provider import infer_asset_type, normalize_symbol
from app.data.types import AssetInfo


class CsvProvider:
    name = "csv"

    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory)
        if not self.directory.is_dir():
            raise ProviderError(f"CSV directory not found: {self.directory}")
        meta_path = self.directory / "assets.json"
        self._meta: dict[str, dict[str, str]] = (
            json.loads(meta_path.read_text()) if meta_path.exists() else {}
        )
        manifest_path = self.directory / "manifest.json"
        # A snapshot folder records how its prices were adjusted; plain CSVs are unknown.
        self.adj_mode: str = (
            json.loads(manifest_path.read_text()).get("adj_mode", "unknown")
            if manifest_path.exists()
            else "unknown"
        )

    def path_for(self, symbol: str) -> Path:
        return self.directory / f"{normalize_symbol(symbol)}.csv"

    def fetch_ohlcv(
        self, symbol: str, start: date, end: date | None = None, interval: str = "1d"
    ) -> pd.DataFrame:
        if interval != "1d":
            raise ProviderError("CsvProvider only serves daily bars.")
        path = self.path_for(symbol)
        if not path.exists():
            raise AssetNotFound(f"No CSV file for {symbol} in {self.directory}.")
        try:
            raw = pd.read_csv(path)
        except (OSError, ValueError) as exc:
            raise ProviderError(f"Cannot read {path}: {exc}") from exc
        df = to_canonical(raw)
        mask = df["date"] >= pd.Timestamp(start)
        if end is not None:
            mask &= df["date"] <= pd.Timestamp(end)
        return df.loc[mask].reset_index(drop=True)

    def get_asset_info(self, symbol: str) -> AssetInfo:
        symbol = normalize_symbol(symbol)
        m = self._meta.get(symbol, {})
        return AssetInfo(
            symbol=symbol,
            asset_type=m.get("asset_type") or infer_asset_type(symbol),  # type: ignore[arg-type]
            name=m.get("name"),
            exchange=m.get("exchange"),
            currency=m.get("currency"),
            timezone=m.get("timezone"),
        )
