"""GET /api/v1/assets (endpoint #2): the asset universe with its stored date range."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas.catalog import AssetOut
from app.database.models import Asset, OhlcvBar
from app.database.repositories.market import asset_group
from app.database.session import get_session

router = APIRouter(tags=["assets"])


@router.get("/assets", response_model=list[AssetOut])
def list_assets(
    type: Literal["equity", "etf", "crypto", "index"] | None = Query(None),  # noqa: A002, B008
    active: bool | None = Query(None),  # noqa: B008
    session: Session = Depends(get_session),  # noqa: B008
) -> list[AssetOut]:
    stats = (
        select(
            OhlcvBar.asset_id,
            func.min(OhlcvBar.date).label("first"),
            func.max(OhlcvBar.date).label("last"),
            func.count().label("bars"),
        )
        .group_by(OhlcvBar.asset_id)
        .subquery()
    )
    query = (
        select(Asset, stats.c.first, stats.c.last, stats.c.bars)
        .outerjoin(stats, stats.c.asset_id == Asset.id)
        .order_by(Asset.symbol)
    )
    if type is not None:
        query = query.where(Asset.asset_type == type)
    if active is not None:
        query = query.where(Asset.is_active.is_(active))
    return [
        AssetOut(
            symbol=a.symbol,
            name=a.name,
            asset_type=a.asset_type,
            exchange=a.exchange,
            currency=a.currency,
            group=asset_group(a),
            first_date=first,
            last_date=last,
            bars=bars or 0,
        )
        for a, first, last, bars in session.execute(query)
    ]


def asset_out(session: Session, asset: Asset) -> AssetOut:
    """AssetOut for one asset, with its stored date range."""
    first, last, n = session.execute(
        select(func.min(OhlcvBar.date), func.max(OhlcvBar.date), func.count()).where(
            OhlcvBar.asset_id == asset.id
        )
    ).one()
    return AssetOut(
        symbol=asset.symbol,
        name=asset.name,
        asset_type=asset.asset_type,
        exchange=asset.exchange,
        currency=asset.currency,
        group=asset_group(asset),
        first_date=first,
        last_date=last,
        bars=n or 0,
    )
