"""GET /indices and GET /indices/compare: market indices, tracked for information only."""

from __future__ import annotations

import math

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import config
from app.api.schemas.common import Meta
from app.api.schemas.indices import IndexComparisonOut, IndexSummary, IndicesOut
from app.core.config import AppConfig
from app.core.exceptions import InsufficientData, InvalidParameter
from app.database.session import get_session
from app.services import index_service

router = APIRouter(tags=["indices"])


@router.get("/indices", response_model=IndicesOut)
def list_indices(
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> IndicesOut:
    """Level, returns, volatility and one-year range of every stored market index."""
    out = []
    for a in index_service.stored_indices(session, cfg.indices):
        close = index_service.closes(session, a.symbol)
        if close.empty:
            continue
        out.append(
            IndexSummary(
                symbol=a.symbol,
                name=a.name,
                exchange=a.exchange,
                currency=a.currency,
                first_date=close.index[0].date(),
                **index_service.summarize(close),
            )
        )
    stored = {i.symbol for i in out}
    return IndicesOut(
        meta=Meta(
            data_as_of=max((i.last_date for i in out), default=None), data_nature="historical"
        ),
        indices=out,
        missing=[s for s in cfg.indices if s not in stored],
    )


@router.get("/indices/compare", response_model=IndexComparisonOut)
def compare_indices(
    symbols: str = Query(description="comma-separated index symbols"),  # noqa: B008
    years: int | None = Query(None, ge=1, le=50, description="default: all history"),  # noqa: B008
    session: Session = Depends(get_session),  # noqa: B008
) -> IndexComparisonOut:
    """Weekly closes, each index rebased to 100 in the first week they all have data."""
    wanted = index_service.index_symbols(session, [s for s in symbols.split(",") if s.strip()])
    if not 1 <= len(wanted) <= 12:
        raise InvalidParameter("Compare between 1 and 12 indices.")
    series = {s: index_service.closes(session, s) for s in wanted}
    empty = [s for s, c in series.items() if c.empty]
    if empty:
        raise InsufficientData(f"No stored bars for {', '.join(empty)}.")
    frame = index_service.rebased(series, years)
    return IndexComparisonOut(
        meta=Meta(
            data_as_of=max(c.index[-1] for c in series.values()).date(), data_nature="historical"
        ),
        base_date=frame.index[0].date(),
        dates=[d.date() for d in frame.index],
        series={s: [None if math.isnan(v) else float(v) for v in frame[s]] for s in wanted},
    )
