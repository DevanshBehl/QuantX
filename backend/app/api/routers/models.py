"""GET /api/v1/models, /models/{version} and /models/{version}/evaluation (#12, #13).

The evaluation view returns what the model's artifact recorded when it was calibrated (the
calibration holdout). Test-set metrics are added in the final evaluation (Week 13).
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas.catalog import ModelDetailOut, ModelEvaluationOut, ModelVersionOut
from app.core.config import REPO_ROOT
from app.core.exceptions import ModelNotFound
from app.database.models import ModelMetric, ModelVersion
from app.database.session import get_session
from app.prediction import registry
from app.prediction.calibration.calibrate import MAX_ECE

router = APIRouter(tags=["models"])


def _metrics(session: Session, version_id: int) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = defaultdict(dict)
    for m in session.scalars(select(ModelMetric).where(ModelMetric.model_version_id == version_id)):
        out[m.split][m.metric_name] = m.value
    return dict(out)


def _summary(session: Session, v: ModelVersion) -> dict[str, object]:
    return {
        "version": v.version,
        "model_type": v.model_type,
        "calibration_method": v.calibration_method,
        "horizon": v.horizon,
        "threshold_mode": v.threshold_mode,
        "threshold_k": v.threshold_k,
        "is_active": v.is_active,
        "is_reliable": v.is_reliable,
        "data_snapshot_sha256": v.data_snapshot_sha256,
        "created_at": v.created_at,
        "metrics": _metrics(session, v.id),
    }


@router.get("/models", response_model=list[ModelVersionOut])
def list_models(session: Session = Depends(get_session)) -> list[ModelVersionOut]:  # noqa: B008
    return [ModelVersionOut(**_summary(session, v)) for v in registry.list_versions(session)]


@router.get("/models/{version}", response_model=ModelDetailOut)
def get_model(version: str, session: Session = Depends(get_session)) -> ModelDetailOut:  # noqa: B008
    v = registry.get_version(session, version)  # raises ModelNotFound → 404 envelope
    return ModelDetailOut(
        **_summary(session, v),
        feature_list=list(v.feature_list),
        config=v.config,
        split_ranges=v.split_ranges,
    )


def _period(d: dict[str, Any] | None) -> dict[str, Any] | None:
    if not d or not {"rows", "start", "end"} <= d.keys():
        return None
    return {
        "rows": d["rows"],
        "start": date.fromisoformat(d["start"]),
        "end": date.fromisoformat(d["end"]),
    }


def _metadata(artifact_path: str) -> dict[str, Any]:
    path = Path(artifact_path)
    file = (path if path.is_absolute() else REPO_ROOT / path) / "metadata.json"
    return json.loads(file.read_text()) if file.exists() else {}


def _reference(score: float | None, skill: float | None) -> float | None:
    return None if score is None or skill is None or skill >= 1 else score / (1 - skill)


def _importance(session: Session, v: ModelVersion, meta: dict[str, Any]) -> dict[str, Any] | None:
    """The stored importance of this version, or of the base model it was calibrated from."""
    source, values = v.version, meta.get("feature_importance")
    if not values and meta.get("base_version"):
        try:
            base = registry.get_version(session, meta["base_version"])
        except ModelNotFound:
            return None
        source, values = base.version, _metadata(base.artifact_path).get("feature_importance")
    if not values:
        return None
    return {
        "method": "total_gain" if v.model_type == "xgb" else "mean_abs_coefficient",
        "source_version": source,
        "values": [{"feature": k, "share": float(x)} for k, x in values.items()],
    }


def _test_time(session: Session, version_id: int) -> str | None:
    row = session.scalars(
        select(ModelMetric).where(
            ModelMetric.model_version_id == version_id, ModelMetric.split == "test"
        )
    ).first()
    return str((row.details or {}).get("evaluated_at")) if row is not None else None


@router.get("/models/{version}/evaluation", response_model=ModelEvaluationOut)
def get_evaluation(
    version: str,
    session: Session = Depends(get_session),  # noqa: B008
) -> ModelEvaluationOut:
    """Calibration-holdout metrics, reliability curves and verdict, abstention and coverage."""
    v = registry.get_version(session, version)
    meta = _metadata(v.artifact_path)
    method = v.calibration_method or "none"
    holdout: dict[str, Any] = meta.get("calibration_holdout_metrics") or {}
    rel = meta.get("reliability")
    bands = (rel or {}).get("bands") or {}
    abst = meta.get("abstention") or {}
    rows = meta.get("calibration_rows") or {}
    return ModelEvaluationOut(
        version=v.version,
        model_type=v.model_type,
        calibration_method=v.calibration_method,
        classes=meta.get("classes", ["DOWN", "SIDEWAYS", "UP"]),
        horizon=v.horizon,
        is_reliable=v.is_reliable,
        trained_on=meta.get("trained_on"),
        training_period=_period(meta.get("training_rows")),
        calibration_fit=_period(rows.get("fit")),
        calibration_holdout=_period(rows.get("holdout")),
        holdout_metrics=holdout,
        cv_mean=(meta.get("metrics") or {}).get("cv", {}).get("mean"),
        reliability=None
        if rel is None
        else {
            "reliable": rel["reliable"],
            "max_ece": MAX_ECE,
            "ece": holdout.get(method, {}).get("ece"),
            "ece_ok": rel["ece_ok"],
            "beats_climatology": rel["beats_climatology"],
            "curves_in_bands": rel["curves_in_bands"],
            "bins_checked": bands.get("bins_checked"),
            "misses": bands.get("misses", []),
            "checked_on": rel.get("checked_on"),
            "provisional": bool(rel.get("provisional")),
        },
        curves=meta.get("reliability_curves") or {},
        abstention_share=abst.get("abstain_share"),
        abstention_reasons=abst.get("reason_share") or {},
        coverage_curve=abst.get("coverage_curve") or [],
        climatology_holdout=None
        if method not in holdout
        else {
            "log_loss": _reference(
                holdout[method].get("log_loss"), holdout[method].get("log_loss_skill")
            ),
            "brier": _reference(holdout[method].get("brier"), holdout[method].get("brier_skill")),
        },
        feature_importance=_importance(session, v, meta),
        test_metrics=(test := _metrics(session, v.id).get("test")),
        climatology_test=None
        if not test
        else {
            "log_loss": _reference(test.get("log_loss"), test.get("log_loss_skill")),
            "brier": _reference(test.get("brier"), test.get("brier_skill")),
        },
        test_evaluated_at=_test_time(session, v.id),
        data_snapshot_sha256=v.data_snapshot_sha256,
    )
