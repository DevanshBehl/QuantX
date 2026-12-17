"""Create all tables. Safe to run repeatedly (existing tables are left alone)."""

from __future__ import annotations

from sqlalchemy import Engine

from app.database.models import Base
from app.database.session import get_engine


def init_db(engine: Engine | None = None) -> Engine:
    engine = engine or get_engine()
    Base.metadata.create_all(engine)
    return engine


if __name__ == "__main__":
    e = init_db()
    print(f"Initialized database at {e.url.database} ({len(Base.metadata.tables)} tables)")
