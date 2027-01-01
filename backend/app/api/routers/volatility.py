"""GET /volatility: how much each asset and fund is likely to move, not which way."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import config
from app.api.schemas.common import Meta
from app.api.schemas.volatility import AssetForecast, ForecastCheck, VolatilityOut
from app.core.config import AppConfig
from app.database.session import get_session
from app.prediction import volatility as vol
from app.services import volatility_service

router = APIRouter(tags=["volatility"])


@router.get("/volatility", response_model=VolatilityOut)
def get_volatility(
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> VolatilityOut:
    """Forecast volatility and a likely price range over the next 5 and 20 sessions. Experimental:
    signals, position sizes and backtests do not use it."""
    found, meta = volatility_service.forecasts(session, cfg)
    checks = []
    for h in vol.HORIZONS:
        for group, g in meta["horizons"][str(h)]["groups"].items():
            checks.append(
                ForecastCheck(
                    group=group,
                    sessions=h,
                    passed=g["better"],
                    improvement=g["improvement"],
                    range_coverage=g["range_coverage"][vol.used(meta, group, h)[0]],
                )
            )
    return VolatilityOut(
        forecasts=[AssetForecast(**f) for f in found],
        checks=checks,
        checked_from=meta["checked_on"][0],
        checked_to=meta["checked_on"][1],
        range_share=meta["range_share"],
        meta=Meta(
            data_as_of=max((f["as_of"] for f in found), default=None),
            model_version=meta["version"],
            data_nature="model_estimate",
        ),
    )
