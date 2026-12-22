"""GET /api/v1/models and /models/{version} (endpoint #12 and a detail view).

The full evaluation endpoint (#13, with test metrics and curves) comes with the final
evaluation; until then a version's stored validation and calibration metrics are returned.
"""

from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas.catalog import ModelDetailOut, ModelVersionOut
from app.database.models import ModelMetric, ModelVersion
from app.database.session import get_session
from app.prediction import registry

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
