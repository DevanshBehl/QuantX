"""GET /anomalies/scan (#9) and GET /anomalies/{symbol} (#8)."""

from __future__ import annotations

from datetime import date
from typing import Literal

import pandas as pd
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import config
from app.api.schemas.common import Meta
from app.api.schemas.market import AlertOut, AnomaliesOut, LayerScores, ScanOut, ScorePoint
from app.core.config import AppConfig
from app.data.provider import normalize_symbol
from app.database.repositories.market import get_tradable_asset
from app.database.session import get_session
from app.manipulation.scoring import CATEGORIES, DETECTOR_VERSION
from app.services.anomaly_service import alerts, scored
from app.services.market_data import check_range, in_range

router = APIRouter(tags=["anomalies"])


def _meta(as_of: date | None) -> Meta:
    return Meta(data_as_of=as_of, detector_version=DETECTOR_VERSION, data_nature="model_estimate")


def _detector(cfg: AppConfig) -> dict[str, object]:
    w = cfg.detector.weights
    return {
        "layer_weights": LayerScores(statistical=w.z, rules=w.rules, isolation_forest=w.iforest),
        "category_cuts": list(cfg.detector.categories),
    }


def _threshold(cfg: AppConfig, category: str) -> float:
    """Lowest score of a category (LOW → 0)."""
    rank = CATEGORIES.index(category)
    return 0.0 if rank == 0 else float(cfg.detector.categories[rank - 1])


# Declared before /anomalies/{symbol}, so "scan" is not taken for a symbol.
@router.get("/anomalies/scan", response_model=ScanOut)
def scan(
    min_category: Literal["low", "moderate", "high", "critical"] = "moderate",
    lookback_days: int = Query(30, ge=1, le=3650),  # noqa: B008
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> ScanOut:
    """Alert episodes across the universe peaking in the last `lookback_days` calendar days
    (counted back from the newest stored bar), highest score first."""
    s = scored(session, cfg)
    cat = min_category.upper()
    table = s.table
    if s.data_as_of is not None:
        since = pd.Timestamp(s.data_as_of) - pd.Timedelta(days=lookback_days)
        table = table.loc[table["date"] > since]
    found = alerts(table.dropna(subset=["sas"]), max(_threshold(cfg, cat), 1e-9))
    return ScanOut(
        **_detector(cfg),
        meta=_meta(s.data_as_of),
        min_category=cat,
        lookback_days=lookback_days,
        alerts=[AlertOut(**a) for a in found],
    )


@router.get("/anomalies/{symbol}", response_model=AnomaliesOut)
def anomalies(
    symbol: str,
    start: date | None = None,
    end: date | None = None,
    min_score: float = Query(0, ge=0, le=100),  # noqa: B008
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> AnomaliesOut:
    """Daily scores in the range (≥ min_score) and one alert per MODERATE-or-higher episode."""
    check_range(start, end)
    asset = get_tradable_asset(session, normalize_symbol(symbol))
    s = scored(session, cfg)
    rows = in_range(s.table.loc[s.table["symbol"] == asset.symbol], start, end)
    rows = rows.dropna(subset=["sas"])
    shown = rows.loc[rows["sas"] >= min_score]
    floor = max(min_score, _threshold(cfg, "MODERATE"))
    as_of = rows["date"].max().date() if len(rows) else s.data_as_of
    return AnomaliesOut(
        **_detector(cfg),
        meta=_meta(as_of),
        symbol=asset.symbol,
        scores=[
            ScorePoint(date=d.date(), score=round(float(v), 2), category=c)
            for d, v, c in shown[["date", "sas", "category"]].itertuples(index=False)
        ],
        alerts=[AlertOut(**a) for a in alerts(rows, floor)],
    )
