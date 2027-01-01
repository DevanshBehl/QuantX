"""FastAPI application factory: routers, error envelope, CORS, request IDs."""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import health
from app.api.routers import (
    anomalies,
    assets,
    backtests,
    currencies,
    data,
    diary,
    funds,
    indices,
    market,
    models,
    overview,
    trading,
    volatility,
)
from app.core.config import get_config, get_settings
from app.core.constants import API_PREFIX, APP_NAME, APP_VERSION
from app.core.exceptions import QuantXError
from app.core.logging import configure_logging, request_id_var
from app.database.init_db import init_db

log = logging.getLogger(__name__)


def _envelope(status: int, code: str, message: str, details: Any = None) -> JSONResponse:
    body = {"error": {"code": code, "message": message, "details": details or {}}}
    return JSONResponse(status_code=status, content=body)


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    get_config()  # fail fast on an invalid config file
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.quantx_log_level)

    app = FastAPI(
        title=f"{APP_NAME} API",
        version=APP_VERSION,
        description="Research and simulated trading only. Not investment advice.",
        lifespan=_lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def _request_id(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        token = request_id_var.set(rid)
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = rid
        return response

    @app.exception_handler(QuantXError)
    async def _quantx_error(_req: Request, exc: QuantXError) -> JSONResponse:
        return _envelope(exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_req: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{k: v for k, v in e.items() if k != "ctx"} for e in exc.errors()]
        return _envelope(422, "VALIDATION_ERROR", "Request validation failed.", {"errors": errors})

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_req: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = "NOT_FOUND" if exc.status_code == 404 else f"HTTP_{exc.status_code}"
        return _envelope(exc.status_code, code, str(exc.detail))

    @app.exception_handler(Exception)
    async def _unhandled(_req: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error")
        return _envelope(500, "INTERNAL_ERROR", "An unexpected error occurred.")

    app.include_router(health.router, prefix=API_PREFIX)
    app.include_router(assets.router, prefix=API_PREFIX)
    app.include_router(models.router, prefix=API_PREFIX)
    app.include_router(data.router, prefix=API_PREFIX)
    app.include_router(market.router, prefix=API_PREFIX)
    app.include_router(indices.router, prefix=API_PREFIX)
    app.include_router(currencies.router, prefix=API_PREFIX)
    app.include_router(volatility.router, prefix=API_PREFIX)
    app.include_router(diary.router, prefix=API_PREFIX)
    app.include_router(funds.router, prefix=API_PREFIX)
    app.include_router(anomalies.router, prefix=API_PREFIX)
    # backtests before trading: /predictions/{symbol}/history must not be read as a prediction
    app.include_router(backtests.router, prefix=API_PREFIX)
    app.include_router(trading.router, prefix=API_PREFIX)
    app.include_router(overview.router, prefix=API_PREFIX)
    return app


app = create_app()
