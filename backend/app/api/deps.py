"""Shared FastAPI dependencies (overridable in tests)."""

from __future__ import annotations

from app.core.config import AppConfig, get_config
from app.data.provider import MarketDataProvider, get_provider


def config() -> AppConfig:
    return get_config()


def provider_factory() -> object:
    """Returns a callable name → provider, so tests can swap in a fake."""
    return get_provider


def make_provider(factory: object, name: str) -> MarketDataProvider:
    return factory(name)  # type: ignore[operator, no-any-return]
