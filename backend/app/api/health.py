"""GET /api/v1/health (endpoint #1)."""

from __future__ import annotations

import logging
from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.schemas.common import HealthOut
from app.core.constants import APP_VERSION
from app.database.models import ModelVersion, OhlcvBar
from app.database.repositories.market import OUTSIDE_IDS
from app.database.session import get_session

router = APIRouter(tags=["system"])
log = logging.getLogger(__name__)


@router.get("/health", response_model=HealthOut)
def health(session: Session = Depends(get_session)) -> HealthOut:  # noqa: B008
    try:
        active: str | None = session.scalar(
            select(ModelVersion.version).where(ModelVersion.is_active.is_(True)).limit(1)
        )
        as_of: date | None = session.scalar(
            select(func.max(OhlcvBar.date)).where(OhlcvBar.asset_id.not_in(OUTSIDE_IDS))
        )
    except SQLAlchemyError:
        log.exception("health check: database unavailable")
        return HealthOut(
            status="degraded",
            db="error",
            active_model_version=None,
            data_as_of=None,
            version=APP_VERSION,
        )
    return HealthOut(
        status="ok", db="ok", active_model_version=active, data_as_of=as_of, version=APP_VERSION
    )
