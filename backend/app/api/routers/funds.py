"""GET /funds: index funds listed outside the US, with experimental estimates."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import config
from app.api.schemas.common import Meta
from app.api.schemas.funds import FundEstimate, FundModel, FundOut, FundsOut
from app.core.config import AppConfig
from app.database.session import get_session
from app.services import funds_service, index_service

router = APIRouter(tags=["funds"])


@router.get("/funds", response_model=FundsOut)
def list_funds(
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> FundsOut:
    """Price changes (own currency, dividends included) and the experimental model's probabilities
    for the next five sessions. Separate from the main model; never a trading decision."""
    found, meta, note = funds_service.estimates_or_note(session, cfg)
    out = []
    for a in funds_service.stored_funds(session, cfg):
        close = index_service.closes(session, a.symbol)
        if close.empty:
            continue
        s = index_service.summarize(close)
        e = found.get(a.symbol)
        out.append(
            FundOut(
                symbol=a.symbol,
                name=a.name,
                follows=cfg.funds[a.symbol],
                currency=a.currency,
                **{
                    k: s[k]
                    for k in ("last_date", "last_close", "change_1d", "change_1m", "change_1y")
                },
                estimate=FundEstimate(**e) if e else None,
            )
        )
    stored = {f.symbol for f in out}
    model = None
    if meta is not None:
        held, rows = meta["calibration_holdout_metrics"], meta["calibration_rows"]["holdout"]
        model = FundModel(
            version=meta["version"],
            horizon=meta["labels"]["horizon"],
            is_reliable=meta["reliability"]["reliable"],
            cv_skill=meta["cv"]["log_loss_skill"],
            holdout_skill=held["log_loss_skill"],
            holdout_ece=held["ece"],
            holdout_start=rows["start"],
            holdout_end=rows["end"],
            holdout_rows=rows["rows"],
        )
    return FundsOut(
        meta=Meta(
            data_as_of=max((f.last_date for f in out), default=None),
            model_version=model.version if model else None,
            data_nature="model_estimate",
        ),
        funds=out,
        missing=[s for s in cfg.funds if s not in stored],
        model=model,
        note=note,
    )
