"""Domain exceptions. FastAPI handlers in app.main map them to the error envelope (plan §18.1)."""

from __future__ import annotations

from typing import Any


class QuantXError(Exception):
    status_code: int = 500
    code: str = "INTERNAL_ERROR"

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class InvalidDateRange(QuantXError):
    status_code, code = 400, "INVALID_DATE_RANGE"


class InvalidParameter(QuantXError):
    status_code, code = 400, "INVALID_PARAMETER"


class AssetNotFound(QuantXError):
    status_code, code = 404, "ASSET_NOT_FOUND"


class RunNotFound(QuantXError):
    status_code, code = 404, "RUN_NOT_FOUND"


class ModelNotFound(QuantXError):
    status_code, code = 404, "MODEL_NOT_FOUND"


class JobAlreadyRunning(QuantXError):
    status_code, code = 409, "JOB_ALREADY_RUNNING"


class InsufficientData(QuantXError):
    status_code, code = 424, "INSUFFICIENT_DATA"


class ProviderError(QuantXError):
    status_code, code = 502, "PROVIDER_ERROR"


class ModelUnavailable(QuantXError):
    status_code, code = 503, "MODEL_UNAVAILABLE"


class SnapshotInvalid(QuantXError):
    status_code, code = 500, "SNAPSHOT_INVALID"
