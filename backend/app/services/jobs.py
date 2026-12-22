"""Background jobs (plan §18.2 #4, #22): a row in `jobs`, run in a FastAPI background task.

Single-process MVP: the job runs in the API process after the response is sent. Its row is
the only shared state, so status survives the request and can be polled at /jobs/{id}.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.exceptions import JobAlreadyRunning, QuantXError
from app.data.provider import MarketDataProvider
from app.database.models import Job
from app.services import anomaly_service, live_service
from app.services.ingest_service import ingest

log = logging.getLogger(__name__)
ACTIVE = ("queued", "running")


def create_job(session: Session, job_type: str, payload: dict[str, Any]) -> Job:
    running = session.scalar(
        select(Job.id).where(Job.type == job_type, Job.status.in_(ACTIVE)).limit(1)
    )
    if running is not None:
        raise JobAlreadyRunning(f"A {job_type} job is already running.", {"job_id": running})
    job = Job(type=job_type, status="queued", progress=0.0, payload=payload)
    session.add(job)
    session.commit()
    return job


def _update(factory: sessionmaker[Session], job_id: int, **values: Any) -> None:
    with factory() as s:
        job = s.get(Job, job_id)
        if job is not None:
            for k, v in values.items():
                setattr(job, k, v)
            s.commit()


def run_ingest(
    factory: sessionmaker[Session],
    job_id: int,
    provider: MarketDataProvider,
    symbols: list[str],
    start: date,
    end: date | None,
    max_gap_days: int,
) -> None:
    """Run an ingest job to completion, recording progress and the outcome on its row."""
    _update(factory, job_id, status="running")

    def progress(i: int, n: int, _symbol: str) -> None:
        _update(factory, job_id, progress=round(0.9 * (i - 1) / max(n, 1), 4))

    try:
        result = ingest(factory, provider, symbols, start, end, max_gap_days, on_progress=progress)
    except QuantXError as exc:
        _update(factory, job_id, status="failed", error=exc.message)
        return
    except Exception as exc:  # noqa: BLE001 - a job must always end in a final state
        log.exception("ingest job %s crashed", job_id)
        _update(factory, job_id, status="failed", error=f"Unexpected error: {exc}")
        return
    anomaly_service.clear_cache()
    live_service.clear_cache()
    failed = {r.symbol: r.error for r in result.failed}
    _update(
        factory,
        job_id,
        status="failed" if failed and not result.ok else "done",
        progress=1.0,
        result_ref=f"ok={len(result.ok)} failed={len(failed)}",
        error=None if not failed else "; ".join(f"{s}: {e}" for s, e in failed.items()),
    )
