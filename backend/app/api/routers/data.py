"""Data endpoints: POST /assets (#3), POST /data/ingest (#4), GET /data/quality/{symbol} (#5),
GET /jobs/{job_id} (#22)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import config, make_provider, provider_factory
from app.api.routers.assets import asset_out
from app.api.schemas.catalog import AssetOut
from app.api.schemas.market import (
    AssetCreate,
    DataQualityOut,
    IngestRequest,
    JobCreated,
    JobOut,
)
from app.core.config import AppConfig
from app.core.exceptions import InsufficientData, InvalidParameter, QuantXError
from app.data.provider import normalize_symbol
from app.data.types import AssetInfo
from app.database.models import DataQualityReport, Job
from app.database.repositories.market import get_asset, upsert_asset
from app.database.session import get_session, get_sessionmaker
from app.services.jobs import create_job, run_ingest

router = APIRouter(tags=["data"])


class JobNotFound(QuantXError):
    status_code, code = 404, "JOB_NOT_FOUND"


@router.post("/assets", response_model=AssetOut, status_code=201)
def add_asset(
    body: AssetCreate,
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
    factory: Any = Depends(provider_factory),  # noqa: B008
) -> AssetOut:
    """Add a symbol to the universe after the data provider confirms it exists. Bars are
    loaded separately with POST /data/ingest."""
    if cfg.data.provider == "csv":
        raise InvalidParameter("Adding assets needs a network provider (data.provider).")
    info = make_provider(factory, cfg.data.provider).get_asset_info(body.symbol)
    if body.asset_type is not None:
        info = AssetInfo(**{**info.__dict__, "asset_type": body.asset_type})
    asset = upsert_asset(session, info)
    session.commit()
    return asset_out(session, asset)


@router.post("/data/ingest", response_model=JobCreated, status_code=202)
def start_ingest(
    body: IngestRequest,
    tasks: BackgroundTasks,
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
    factory: Any = Depends(provider_factory),  # noqa: B008
) -> JobCreated:
    """Queue a download-clean-store run; poll GET /jobs/{job_id} for its progress."""
    if body.provider == "csv":
        raise InvalidParameter("The csv provider is for the command line (scripts/ingest.py).")
    provider = make_provider(factory, body.provider)
    job = create_job(session, "ingest", body.model_dump(mode="json"))
    tasks.add_task(
        run_ingest,
        get_sessionmaker(),
        job.id,
        provider,
        body.symbols,
        body.start,
        body.end,
        cfg.data.max_gap_days,
    )
    return JobCreated(job_id=job.id)


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: int, session: Session = Depends(get_session)) -> JobOut:  # noqa: B008
    job = session.get(Job, job_id)
    if job is None:
        raise JobNotFound(f"Job {job_id} does not exist.", {"job_id": job_id})
    return JobOut.model_validate(job, from_attributes=True)


@router.get("/data/quality/{symbol}", response_model=DataQualityOut)
def data_quality(symbol: str, session: Session = Depends(get_session)) -> DataQualityOut:  # noqa: B008
    """The most recent data-quality report for the asset."""
    asset = get_asset(session, normalize_symbol(symbol))
    report = session.scalar(
        select(DataQualityReport)
        .where(DataQualityReport.asset_id == asset.id)
        .order_by(DataQualityReport.run_at.desc(), DataQualityReport.id.desc())
        .limit(1)
    )
    if report is None:
        raise InsufficientData(f"No data-quality report for {asset.symbol} yet: ingest it first.")
    return DataQualityOut(
        symbol=asset.symbol,
        run_at=report.run_at,
        rows_fetched=report.rows_fetched,
        rows_stored=report.rows_stored,
        duplicates=report.duplicates,
        rejected=report.rejected,
        gaps=report.gaps,
        first_date=report.first_date,
        last_date=report.last_date,
        snapshot_sha256=report.snapshot_sha256,
        details=report.details or {},
    )
