"""The model registry: which trained models exist, and which one the API serves (plan §11.5).

Artifacts on disk (`artifacts.py`) hold the models themselves. The `model_versions` table holds
one row per registered version with the same metadata and two flags:

* `is_active`: the version the API serves. At most one at a time; `activate` switches it.
* `is_reliable`: set after calibration (Week 7), when the reliability rule has been checked.
  Until then every version is "not reliable", and the decision engine will force NO TRADE.

Validation metrics go to `model_metrics` (split `val`, with the scheme in `details`).
Climatology is a reference, not a servable model, so it is not registered.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT
from app.core.exceptions import ModelNotFound
from app.database.models import ModelMetric, ModelVersion
from app.prediction.artifacts import load_artifact

SERVABLE = ("logreg", "xgb")
METRIC_NAMES = (
    "log_loss",
    "brier",
    "ece",
    "classwise_ece",
    "accuracy",
    "balanced_accuracy",
    "macro_f1",
    "roc_auc_ovr",
    "log_loss_skill",
    "brier_skill",
)


def _relative(folder: Path) -> str:
    folder = folder.resolve()
    try:
        return str(folder.relative_to(REPO_ROOT))
    except ValueError:
        return str(folder)


def register(
    session: Session,
    folder: Path,
    metadata: dict[str, Any],
    val_metrics: dict[str, Any] | None = None,
    scheme: str = "walk_forward_cv",
    split: str = "val",
    is_reliable: bool = False,
) -> ModelVersion:
    """Add a saved artifact to the registry, inactive. Returns the new row.

    `split` is where `val_metrics` were measured ('val' for tuning CV, 'calib' for the held-out
    calibration quarter). `is_reliable` should only be True for a calibrated version that
    passed the reliability rule."""
    model_type = metadata["model_type"]
    if model_type not in SERVABLE:
        raise ValueError(f"only {SERVABLE} can be registered, not {model_type!r}")
    labels = metadata["labels"]
    version = ModelVersion(
        version=metadata["version"],
        model_type=model_type,
        calibration_method=metadata.get("calibration"),
        horizon=labels["horizon"],
        threshold_mode=labels["threshold_mode"],
        threshold_k=labels.get("k"),
        feature_list=list(metadata["feature_list"]),
        config={
            "params": metadata.get("params", {}),
            "seed": metadata.get("seed"),
            "trained_on": metadata.get("trained_on"),
            "splits": metadata.get("splits"),
        },
        data_snapshot_sha256=metadata["data_snapshot_sha256"],
        split_ranges=metadata.get("split_ranges", {}),
        artifact_path=_relative(folder),
        is_active=False,
        is_reliable=is_reliable,
    )
    session.add(version)
    session.flush()
    for name, value in (val_metrics or {}).items():
        if name in METRIC_NAMES and value == value:  # skip NaN
            session.add(
                ModelMetric(
                    model_version_id=version.id,
                    split=split,
                    metric_name=name,
                    value=float(value),
                    details={"scheme": scheme},
                )
            )
    session.flush()
    return version


def get_version(session: Session, version: str) -> ModelVersion:
    row = session.scalar(select(ModelVersion).where(ModelVersion.version == version))
    if row is None:
        raise ModelNotFound(f"Model version {version!r} is not registered.", {"version": version})
    return row


def list_versions(session: Session) -> list[ModelVersion]:
    return list(session.scalars(select(ModelVersion).order_by(ModelVersion.created_at.desc())))


def activate(session: Session, version: str) -> ModelVersion:
    """Make `version` the one served; every other version becomes inactive."""
    row = get_version(session, version)
    session.execute(update(ModelVersion).values(is_active=False))
    row.is_active = True
    session.flush()
    return row


def active_version(session: Session) -> ModelVersion | None:
    return session.scalar(select(ModelVersion).where(ModelVersion.is_active.is_(True)))


def metrics_of(session: Session, version: str) -> dict[str, float]:
    row = get_version(session, version)
    rows = session.scalars(select(ModelMetric).where(ModelMetric.model_version_id == row.id))
    return {m.metric_name: m.value for m in rows}


def load_model(row: ModelVersion) -> tuple[Any, dict[str, Any]]:
    """Load the artifact a registry row points to."""
    path = Path(row.artifact_path)
    return load_artifact(path if path.is_absolute() else REPO_ROOT / path)


def record_metrics(
    session: Session, version: str, split: str, metrics: dict[str, Any], details: dict[str, Any]
) -> int:
    """Store (or replace) one split's metrics for a version, e.g. the final test metrics."""
    row = get_version(session, version)
    old = session.scalars(
        select(ModelMetric).where(
            ModelMetric.model_version_id == row.id, ModelMetric.split == split
        )
    ).all()
    for m in old:
        session.delete(m)
    n = 0
    for name, value in metrics.items():
        if name in METRIC_NAMES and isinstance(value, int | float) and value == value:
            session.add(
                ModelMetric(
                    model_version_id=row.id,
                    split=split,
                    metric_name=name,
                    value=float(value),
                    details=details,
                )
            )
            n += 1
    session.flush()
    return n
