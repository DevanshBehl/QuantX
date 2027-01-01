"""GET /indices, /indices/compare and /indices/alerts: market indices, for
information only."""

from __future__ import annotations

import math
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import config
from app.api.schemas.common import Meta
from app.api.schemas.indices import (
    IndexAlert,
    IndexAlertsOut,
    IndexComparisonOut,
    IndexSummary,
    IndicesOut,
)
from app.core.config import AppConfig
from app.core.exceptions import InsufficientData, InvalidParameter
from app.database.session import get_session
from app.manipulation import index_moves
from app.services import fx_service, index_alerts, index_service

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
    currency: str | None = Query(None, description="default: each index's own"),  # noqa: B008
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> IndexComparisonOut:
    """Weekly closes, each index rebased to 100 in the first week they all have data. With
    `currency`, every close is first converted at that day's exchange rate."""
    wanted = index_service.index_symbols(session, [s for s in symbols.split(",") if s.strip()])
    if not 1 <= len(wanted) <= 12:
        raise InvalidParameter("Compare between 1 and 12 indices.")
    series = {s: index_service.closes(session, s) for s in wanted}
    empty = [s for s, c in series.items() if c.empty]
    if empty:
        raise InsufficientData(f"No stored bars for {', '.join(empty)}.")
    if currency is not None:
        currency = fx_service.check_currency(cfg, currency)
        series = {
            s: index_service.in_currency(session, s, close, currency) for s, close in series.items()
        }
    frame = index_service.rebased(series, years)
    return IndexComparisonOut(
        meta=Meta(
            data_as_of=max(c.index[-1] for c in series.values()).date(), data_nature="historical"
        ),
        base_date=frame.index[0].date(),
        currency=currency,
        dates=[d.date() for d in frame.index],
        series={s: [None if math.isnan(v) else float(v) for v in frame[s]] for s in wanted},
    )


@router.get("/indices/alerts", response_model=IndexAlertsOut)
def unusual_moves(
    symbol: str | None = None,
    min_level: Literal["unusual", "extreme"] = "unusual",
    lookback_days: int = Query(365, ge=1, le=36_500),  # noqa: B008
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> IndexAlertsOut:
    """Unusually large index moves, from prices only, in the last `lookback_days` calendar days
    (counted back from the newest index bar), newest first. Not the Suspicious Activity Score."""
    wanted = index_service.index_symbols(session, [symbol])[0] if symbol else None
    moves = index_alerts.moves(session, cfg)
    newest = moves.table["date"].max().date()
    since = newest - timedelta(days=lookback_days)
    names = {a.symbol: a.name for a in index_service.stored_indices(session, cfg.indices)}
    return IndexAlertsOut(
        meta=Meta(
            data_as_of=newest,
            detector_version=index_moves.VERSION,
            data_nature="model_estimate",
        ),
        lookback_days=lookback_days,
        alerts=[
            IndexAlert(**a, name=names.get(a["symbol"]))
            for a in moves.alerts(min_level.upper())
            if a["date"] > since and wanted in (None, a["symbol"])
        ],
    )
