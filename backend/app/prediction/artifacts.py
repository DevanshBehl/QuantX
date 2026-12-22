"""Saving and loading trained models with everything needed to reproduce them (plan §11.5).

Each model goes in its own folder:

    ml/artifacts/<model>/<version>/model.joblib     the fitted estimator
    ml/artifacts/<model>/<version>/metadata.json    what it was trained on, how, and its scores

The version is `<model>-<YYYYMMDD>-<git short sha>`, with `-2`, `-3`, … added when that name is
already taken. Every training run also appends a row to `ml/artifacts/runs.csv`, including runs
whose models are not kept, so the number of experiments is never hidden.

`joblib` files are gitignored; `metadata.json` and `runs.csv` are versioned.
"""

from __future__ import annotations

import csv
import json
import platform
import subprocess
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

import joblib

from app.core.config import REPO_ROOT

MODEL_FILE = "model.joblib"
METADATA_FILE = "metadata.json"
RUNS_FILE = "runs.csv"
RUN_COLUMNS = (
    "created_at",
    "version",
    "model",
    "snapshot_sha256",
    "git_commit",
    "params",
    "val_log_loss",
    "val_brier",
    "val_ece",
    "val_accuracy",
    "kept",
    "note",
)
LIBRARIES = ("numpy", "pandas", "scikit-learn", "xgboost", "joblib", "scipy")


def git_commit(repo: Path = REPO_ROOT) -> str | None:
    """HEAD's commit hash, with `+dirty` if there are uncommitted changes; None outside git."""
    try:
        sha = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=repo,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return f"{sha}+dirty" if dirty else sha


def library_versions() -> dict[str, str]:
    out = {"python": platform.python_version()}
    for lib in LIBRARIES:
        try:
            out[lib] = version(lib)
        except PackageNotFoundError:
            out[lib] = "missing"
    return out


def make_version(model: str, when: datetime, commit: str | None) -> str:
    short = commit[:7] if commit else "nogit"
    return f"{model}-{when:%Y%m%d}-{short}"


def save_artifact(
    model: Any,
    name: str,
    metadata: dict[str, Any],
    root: Path,
    when: datetime | None = None,
    suffix: str | None = None,
) -> Path:
    """Write model + metadata to a new folder and return it. Never overwrites a version.

    `suffix` is appended to the version, e.g. the calibration method:
    xgb-20270310-a1b2c3d-sigmoid.
    """
    when = when or datetime.now(UTC)
    commit = git_commit()
    base = make_version(name, when, commit) + (f"-{suffix}" if suffix else "")
    folder, n = root / name / base, 1
    while folder.exists():
        n += 1
        folder = root / name / f"{base}-{n}"
    folder.mkdir(parents=True)
    meta = {
        "version": folder.name,
        "model": name,
        "created_at": when.isoformat(timespec="seconds"),
        "git_commit": commit,
        "libraries": library_versions(),
        **metadata,
    }
    joblib.dump(model, folder / MODEL_FILE)
    (folder / METADATA_FILE).write_text(json.dumps(meta, indent=2, default=str) + "\n")
    return folder


def load_artifact(folder: Path | str) -> tuple[Any, dict[str, Any]]:
    folder = Path(folder)
    metadata = json.loads((folder / METADATA_FILE).read_text())
    return joblib.load(folder / MODEL_FILE), metadata


def append_run(root: Path, row: dict[str, Any]) -> None:
    """Add one line to runs.csv (created with a header the first time)."""
    path = root / RUNS_FILE
    root.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=RUN_COLUMNS, extrasaction="ignore")
        if new:
            writer.writeheader()
        writer.writerow(
            {k: json.dumps(v) if isinstance(v, dict | list) else v for k, v in row.items()}
        )
