"""Backtests (#18–#21) and walk-forward prediction history (#11)."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import config
from app.api.schemas.backtests import (
    BacktestRequest,
    BacktestResult,
    BacktestSummary,
    EquityPoint,
    HistoryPoint,
    PredictionHistoryOut,
    RunCreated,
    TradeOut,
    TradesOut,
)
from app.api.schemas.common import Meta
from app.core.config import AppConfig, get_settings
from app.core.constants import CLASSES
from app.core.exceptions import InvalidParameter, RunNotFound
from app.data.provider import normalize_symbol
from app.database.models import Asset, BacktestEquity, BacktestRun, SimulatedTrade
from app.database.repositories.market import get_tradable_asset
from app.database.session import get_session, get_sessionmaker
from app.prediction.walk_forward import reasons_list
from app.prediction.wf_store import load_run
from app.services.backtest_service import run_job
from app.services.jobs import create_job
from app.services.market_data import check_range

router = APIRouter(tags=["backtests"])


def _includes_test(cfg: AppConfig, end: date) -> bool:
    return end > cfg.splits.calib_end


def _run(session: Session, run_id: int) -> BacktestRun:
    row = session.get(BacktestRun, run_id)
    if row is None:
        raise RunNotFound(f"Backtest run {run_id} does not exist.", {"run_id": run_id})
    return row


@router.post("/backtests", response_model=RunCreated, status_code=202)
def create_backtest(
    body: BacktestRequest,
    tasks: BackgroundTasks,
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> RunCreated:
    """Queue a backtest of the full system on walk-forward predictions; poll /jobs/{job_id}."""
    if body.allow_short:
        raise InvalidParameter("Short selling is not simulated yet (long-only backtests).")
    for sym in body.symbols:
        get_tradable_asset(session, sym)  # 404 for unknown symbols, 4xx for indices
    job = create_job(session, "backtest", body.model_dump(mode="json"))
    run = BacktestRun(
        name=body.name
        or f"{', '.join(body.symbols[:3])}{'…' if len(body.symbols) > 3 else ''}"
        f" {body.start}–{body.end}",
        status="queued",
        symbols=body.symbols,
        start_date=body.start,
        end_date=body.end,
        config=body.model_dump(mode="json"),
    )
    session.add(run)
    session.commit()
    tasks.add_task(
        run_job,
        get_sessionmaker(),
        job.id,
        run.id,
        body.model_dump(mode="json"),
        cfg,
        get_settings().quantx_artifact_dir,
    )
    return RunCreated(run_id=run.id, job_id=job.id)


@router.get("/backtests", response_model=list[BacktestSummary])
def list_backtests(
    limit: int = Query(50, ge=1, le=500),  # noqa: B008
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> list[BacktestSummary]:
    rows = session.scalars(select(BacktestRun).order_by(BacktestRun.id.desc()).limit(limit))
    out = []
    for r in rows:
        m: dict[str, Any] = r.metrics or {}
        out.append(
            BacktestSummary(
                run_id=r.id,
                name=r.name,
                status=r.status,
                symbols=list(r.symbols),
                start=r.start_date,
                end=r.end_date,
                created_at=r.created_at,
                finished_at=r.finished_at,
                total_return=m.get("total_return"),
                sharpe=m.get("sharpe"),
                max_drawdown=m.get("max_drawdown"),
                n_trades=m.get("n_trades"),
                benchmark_total_return=(r.benchmark_metrics or {}).get("total_return"),
                includes_test_period=_includes_test(cfg, r.end_date),
                error=r.error,
            )
        )
    return out


@router.get("/backtests/{run_id}", response_model=BacktestResult)
def get_backtest(
    run_id: int,
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> BacktestResult:
    r = _run(session, run_id)
    curve = session.scalars(
        select(BacktestEquity).where(BacktestEquity.run_id == run_id).order_by(BacktestEquity.date)
    ).all()
    return BacktestResult(
        run_id=r.id,
        name=r.name,
        status=r.status,
        config=r.config,
        metrics=r.metrics,
        benchmark_metrics=r.benchmark_metrics,
        equity_curve=[
            EquityPoint(
                date=e.date,
                equity=e.equity,
                benchmark_equity=e.benchmark_equity,
                drawdown=e.drawdown,
                exposure=e.exposure,
            )
            for e in curve
        ],
        includes_test_period=_includes_test(cfg, r.end_date),
        error=r.error,
        meta=Meta(
            data_as_of=curve[-1].date if curve else None,
            model_version=(r.metrics or {}).get("walk_forward_run"),
            data_nature="simulated",
        ),
    )


@router.get("/backtests/{run_id}/trades", response_model=TradesOut)
def get_trades(
    run_id: int,
    page: int = Query(1, ge=1),  # noqa: B008
    page_size: int = Query(100, ge=1, le=500),  # noqa: B008
    session: Session = Depends(get_session),  # noqa: B008
) -> TradesOut:
    _run(session, run_id)
    total = (
        session.scalar(
            select(func.count()).select_from(SimulatedTrade).where(SimulatedTrade.run_id == run_id)
        )
        or 0
    )
    rows = session.execute(
        select(SimulatedTrade, Asset.symbol)
        .join(Asset, Asset.id == SimulatedTrade.asset_id)
        .where(SimulatedTrade.run_id == run_id)
        .order_by(SimulatedTrade.entry_date, SimulatedTrade.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return TradesOut(
        run_id=run_id,
        page=page,
        page_size=page_size,
        total=total,
        trades=[
            TradeOut(
                symbol=sym,
                side=t.side,
                entry_date=t.entry_date,
                entry_price=t.entry_price,
                exit_date=t.exit_date,
                exit_price=t.exit_price,
                quantity=t.quantity,
                costs=t.costs,
                pnl=t.pnl,
                return_pct=t.return_pct,
                exit_reason=t.exit_reason,
            )
            for t, sym in rows
        ],
    )


@router.get("/predictions/{symbol}/history", response_model=PredictionHistoryOut)
def prediction_history(
    symbol: str,
    start: date | None = None,
    end: date | None = None,
    session: Session = Depends(get_session),  # noqa: B008
) -> PredictionHistoryOut:
    """Walk-forward out-of-sample predictions: each made by a model fitted only on earlier data."""
    check_range(start, end)
    sym = get_tradable_asset(session, normalize_symbol(symbol)).symbol
    preds, meta = load_run(root=get_settings().quantx_artifact_dir)
    rows = preds.loc[preds["symbol"] == sym]
    if start is not None:
        rows = rows.loc[rows["date"] >= str(start)]
    if end is not None:
        rows = rows.loc[rows["date"] <= str(end)]
    points = []
    for r in rows.itertuples(index=False):
        p = [r.p_down, r.p_side, r.p_up]
        ok = r.status == "OK"
        points.append(
            HistoryPoint(
                as_of=r.date.date(),
                probabilities={"down": r.p_down, "sideways": r.p_side, "up": r.p_up},
                predicted_class=CLASSES[max(range(3), key=p.__getitem__)] if ok else None,
                status=r.status,
                abstain_reasons=reasons_list(r.reasons),
                fold=int(r.fold),
                is_model_reliable=bool(r.model_reliable),
                realized=CLASSES[int(r.label)] if r.label == r.label else None,
            )
        )
    last = points[-1].as_of if points else None
    return PredictionHistoryOut(
        symbol=sym,
        walk_forward_run=meta["run"],
        points=points,
        meta=Meta(data_as_of=last, model_version=meta["run"], data_nature="model_estimate"),
    )
