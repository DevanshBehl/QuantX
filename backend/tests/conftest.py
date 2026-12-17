from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.core import config
from app.database import session as db_session
from app.database.init_db import init_db
from app.database.session import make_engine


def _clear_caches() -> None:
    config.get_settings.cache_clear()
    config.get_config.cache_clear()
    db_session.get_engine.cache_clear()
    db_session.get_sessionmaker.cache_clear()


@pytest.fixture
def tmp_db_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Point the app at a fresh SQLite file for this test only."""
    path = tmp_path / "test.db"
    monkeypatch.setenv("QUANTX_DB_PATH", str(path))
    _clear_caches()
    yield path
    if db_session.get_engine.cache_info().currsize:
        db_session.get_engine().dispose()
    _clear_caches()


@pytest.fixture
def client(tmp_db_path: Path) -> Iterator[TestClient]:
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    eng = make_engine(tmp_path / "schema.db")
    init_db(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    with Session(engine) as s:
        yield s
