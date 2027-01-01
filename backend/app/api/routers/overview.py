"""GET /api/v1/overview (endpoint #23): one summary for the dashboard's Overview page.

Each part degrades on its own: without an active model the signal counts and model summary are
null (with a note), without enough history there are no alerts, and without a finished
backtest `latest_backtest` is null. The page can always render.
"""

from __future__ import annotations

from datetime import date

import pandas as pd
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import config
from app.api.routers.anomalies import _threshold
from app.api.routers.models import _metrics
from app.api.schemas.common import Meta
from app.api.schemas.market import AlertOut
from app.api.schemas.overview import DataQualitySummary, LatestBacktest, ModelSummary, OverviewOut
from app.core.config import AppConfig
from app.core.exceptions import InsufficientData, ModelUnavailable
from app.database.models import Asset, BacktestRun, DataQualityReport, OhlcvBar
from app.database.repositories.market import INDEX_IDS
from app.database.session import get_session
from app.decision.engine import decision_counts
from app.manipulation.scoring import DETECTOR_VERSION
from app.prediction import registry
from app.services import live_service
from app.services.anomaly_service import alerts, scored

router = APIRouter(tags=["overview"])

STALE_DAYS = 5  # a long weekend plus a holiday; crypto trades every day


def _quality(session: Session, as_of: date | None) -> DataQualitySummary | None:
    latest = (
        select(func.max(DataQualityReport.id))
        .where(DataQualityReport.asset_id.not_in(INDEX_IDS))
        .group_by(DataQualityReport.asset_id)
        .scalar_subquery()
    )
    reports = session.scalars(
        select(DataQualityReport).where(DataQualityReport.id.in_(latest))
    ).all()
    if not reports:
        return None
    symbols = {a: sym for a, sym in session.execute(select(Asset.id, Asset.symbol))}
    newest = (
        select(OhlcvBar.asset_id, func.max(OhlcvBar.date))
        .where(OhlcvBar.asset_id.not_in(INDEX_IDS))
        .group_by(OhlcvBar.asset_id)
    )
    last_bar = {a: d for a, d in session.execute(newest)}
    stale = sorted(
        symbols[a]
        for a, d in last_bar.items()
        if as_of is not None and d is not None and (as_of - d).days > STALE_DAYS
    )
    flagged = session.scalar(
        select(func.count())
        .select_from(OhlcvBar)
        .where(OhlcvBar.quality_flags != 0, OhlcvBar.asset_id.not_in(INDEX_IDS))
    )
    return DataQualitySummary(
        assets_reported=len(reports),
        rows_stored=sum(r.rows_stored for r in reports),
        rejected=sum(r.rejected for r in reports),
        duplicates=sum(r.duplicates for r in reports),
        gaps=sum(r.gaps for r in reports),
        flagged_bars=flagged or 0,
        last_ingest=max(r.run_at for r in reports),
        snapshots=sorted({r.snapshot_sha256 for r in reports if r.snapshot_sha256}),
        stale_assets=stale,
    )


@router.get("/overview", response_model=OverviewOut)
def get_overview(
    alert_days: int = Query(30, ge=1, le=3650),  # noqa: B008
    top: int = Query(5, ge=1, le=50),  # noqa: B008
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> OverviewOut:
    """Universe size, data date, decision counts, the top recent alerts (MODERATE or higher,
    peaking in the last `alert_days` days), the active model and the latest finished backtest."""
    notes: list[str] = []
    universe = (
        session.scalar(
            select(func.count())
            .select_from(Asset)
            .where(Asset.is_active, Asset.asset_type != "index")
        )
        or 0
    )
    as_of: date | None = session.scalar(
        select(func.max(OhlcvBar.date)).where(OhlcvBar.asset_id.not_in(INDEX_IDS))
    )

    counts: dict[str, int] | None = None
    try:
        counts = decision_counts([s for s, _ in live_service.signals(session, cfg)])
    except (ModelUnavailable, InsufficientData) as exc:
        notes.append(f"No signals: {exc.message}")

    top_alerts: list[AlertOut] = []
    try:
        s = scored(session, cfg)
        table = s.table.dropna(subset=["sas"])
        if s.data_as_of is not None:
            since = pd.Timestamp(s.data_as_of) - pd.Timedelta(days=alert_days)
            table = table.loc[table["date"] > since]
        top_alerts = [AlertOut(**a) for a in alerts(table, _threshold(cfg, "MODERATE"))[:top]]
    except InsufficientData as exc:
        notes.append(f"No anomaly scores: {exc.message}")

    model: ModelSummary | None = None
    row = registry.active_version(session)
    if row is None:
        notes.append("No active model.")
    else:
        metrics = _metrics(session, row.id)
        split = "calib" if "calib" in metrics else next(iter(metrics), None)
        model = ModelSummary(
            version=row.version,
            model_type=row.model_type,
            calibration_method=row.calibration_method,
            horizon=row.horizon,
            is_reliable=row.is_reliable,
            metrics_split=split,
            metrics=metrics.get(split, {}) if split else {},
        )

    run = session.scalars(
        select(BacktestRun).where(BacktestRun.status == "done").order_by(BacktestRun.id.desc())
    ).first()
    latest = None
    if run is not None:
        m, b = run.metrics or {}, run.benchmark_metrics or {}
        latest = LatestBacktest(
            run_id=run.id,
            name=run.name,
            start=run.start_date,
            end=run.end_date,
            finished_at=run.finished_at,
            total_return=m.get("total_return"),
            sharpe=m.get("sharpe"),
            max_drawdown=m.get("max_drawdown"),
            n_trades=m.get("n_trades"),
            benchmark_total_return=b.get("total_return"),
            includes_test_period=run.end_date > cfg.splits.calib_end,
        )

    return OverviewOut(
        meta=Meta(
            data_as_of=as_of,
            model_version=row.version if row else None,
            detector_version=DETECTOR_VERSION,
            data_nature="historical",
        ),
        universe_size=universe,
        data_as_of=as_of,
        signal_counts=counts,
        top_alerts=top_alerts,
        alert_days=alert_days,
        model_summary=model,
        latest_backtest=latest,
        data_quality=_quality(session, as_of),
        notes=notes,
    )
