"""Create the SQLite database and all tables. Run with the backend venv:

    backend/.venv/bin/python scripts/init_db.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.database.init_db import init_db  # noqa: E402
from app.database.models import Base  # noqa: E402

engine = init_db()
print(f"Initialized {engine.url.database} ({len(Base.metadata.tables)} tables)")
