"""Build the pooled modelling dataset from a snapshot: features + labels + split per row.

One row = one asset on one day. Assets are stacked into a single table (a *pooled* dataset),
which gives one model ~100k examples instead of ~4k per asset. That only works because every
feature is scale-free.

The result keeps every row, including ones a model cannot train on yet, and says which are
usable:

* `has_features`: all features present (false during warm-up and right after gaps),
* `has_label`: the future is known (false for the last h bars of each asset),
* `split`: train / val / calib / test, or purge / embargo.

`close` and `quality_flags` ride along for the decision engine (entry price, data checks);
they are not features.

Training uses rows with both flags and a train split; live prediction uses the newest rows,
which have features but no label yet.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from app.core.config import AppConfig
from app.data.loader import SnapshotData
from app.data.sessions import is_global
from app.features.labels import LABEL_COLUMNS, make_labels
from app.features.market_features import (
    FEATURE_COLUMNS,
    asset_features,
    attach_market_context,
    market_context,
)
from app.features.splits import SPLITS, assign_splits

ID_COLUMNS = ("symbol", "asset_type", "date")
PRICE_COLUMNS = ("close", "quality_flags")  # for the decision engine, not features


@dataclass
class Dataset:
    frame: pd.DataFrame
    feature_columns: tuple[str, ...]
    snapshot_sha256: str
    params: dict[str, Any]

    @property
    def usable(self) -> pd.DataFrame:
        """Rows a model can be trained or evaluated on (any split)."""
        f = self.frame
        return f.loc[f["has_features"] & f["has_label"] & f["split"].isin(SPLITS)]

    @property
    def latest(self) -> pd.DataFrame:
        """Each asset's newest row with complete features: what live prediction uses."""
        f = self.frame.loc[self.frame["has_features"]]
        return f.loc[f.groupby("symbol")["date"].idxmax()]


def build_dataset(data: SnapshotData, cfg: AppConfig) -> Dataset:
    if cfg.benchmark not in data.bars:
        raise ValueError(f"benchmark {cfg.benchmark} is not in the snapshot")
    context = market_context(data.bars[cfg.benchmark])
    lab = cfg.labels

    frames = []
    for symbol, bars in data.bars.items():
        bars = bars.sort_values("date").reset_index(drop=True)
        lagged = is_global(data.timezone(symbol))
        feats = asset_features(bars).join(attach_market_context(bars["date"], context, lagged))
        labels = make_labels(bars, lab.horizon, lab.threshold_mode, lab.k, lab.fixed_threshold)
        part = pd.concat(
            [
                pd.DataFrame(
                    {
                        "symbol": symbol,
                        "asset_type": data.asset_type(symbol),
                        "date": bars["date"],
                        "close": bars["close"],
                        "quality_flags": bars.get("quality_flags", 0),
                    }
                ),
                feats[list(FEATURE_COLUMNS)],
                labels,
            ],
            axis=1,
        )
        frames.append(part)

    frame = pd.concat(frames, ignore_index=True)
    frame["has_features"] = frame[list(FEATURE_COLUMNS)].notna().all(axis=1)
    frame["has_label"] = frame["label"].notna()
    frame["split"] = assign_splits(frame["date"], frame["label_end"], cfg.splits)
    frame = frame.sort_values(["date", "symbol"], kind="stable").reset_index(drop=True)
    return Dataset(
        frame=frame,
        feature_columns=FEATURE_COLUMNS,
        snapshot_sha256=data.sha256,
        params={
            "labels": lab.model_dump(),
            "splits": cfg.splits.model_dump(mode="json"),
            "benchmark": cfg.benchmark,
            "label_columns": LABEL_COLUMNS,
        },
    )
