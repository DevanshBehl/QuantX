"""Saved walk-forward runs: ml/artifacts/walkforward/<run>/{predictions.csv.gz, metadata.json}.

The predictions file is regenerable and gitignored; metadata.json (recipe, folds, snapshot) is
kept, like a model artifact's metadata.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from app.core.exceptions import ModelUnavailable
from app.prediction.artifacts import git_commit, library_versions, make_version
from app.prediction.walk_forward import Fold, Recipe

FOLDER = "walkforward"
PREDICTIONS = "predictions.csv.gz"
METADATA = "metadata.json"


def save_run(
    predictions: pd.DataFrame,
    folds: list[Fold],
    recipe: Recipe,
    root: Path,
    extra: dict[str, Any] | None = None,
    when: datetime | None = None,
) -> Path:
    when = when or datetime.now(UTC)
    base = make_version("wf", when, git_commit())
    folder, n = root / FOLDER / base, 1
    while folder.exists():
        n += 1
        folder = root / FOLDER / f"{base}-{n}"
    folder.mkdir(parents=True)
    predictions.to_csv(folder / PREDICTIONS, index=False, compression="gzip")
    meta = {
        "run": folder.name,
        "created_at": when.isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "libraries": library_versions(),
        "recipe": asdict(recipe),
        "folds": [asdict(f) for f in folds],
        "rows": len(predictions),
        "first_date": str(pd.Timestamp(predictions["date"].min()).date()),
        "last_date": str(pd.Timestamp(predictions["date"].max()).date()),
        **(extra or {}),
    }
    (folder / METADATA).write_text(json.dumps(meta, indent=2, default=str) + "\n")
    return folder


def latest_run(root: Path) -> Path | None:
    runs = [p for p in (root / FOLDER).glob("wf-*") if (p / PREDICTIONS).exists()]
    return (
        max(runs, key=lambda p: json.loads((p / METADATA).read_text())["created_at"] + p.name)
        if runs
        else None
    )


def load_run(
    folder: Path | None = None, root: Path | None = None
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """A run's predictions and metadata (the newest run under `root` if no folder is given).
    Cached per folder and file time; callers must not modify the returned frame."""
    if folder is None:
        if root is None:
            raise ValueError("give a folder or a root")
        folder = latest_run(root)
        if folder is None:
            raise ModelUnavailable(
                "No walk-forward predictions found: run ml/training/walk_forward.py first."
            )
    return _read(str(folder), (folder / PREDICTIONS).stat().st_mtime)


@lru_cache(maxsize=4)
def _read(folder: str, _mtime: float) -> tuple[pd.DataFrame, dict[str, Any]]:
    path = Path(folder)
    df = pd.read_csv(path / PREDICTIONS, parse_dates=["date", "label_end"])
    df["reasons"] = df["reasons"].fillna("")
    return df, json.loads((path / METADATA).read_text())
