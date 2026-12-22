"""Write the backend's OpenAPI schema to frontend/openapi.json (no server needed).

    backend/.venv/bin/python scripts/export_openapi.py
    cd frontend && npm run gen:api      # → src/types/api.d.ts
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.main import create_app  # noqa: E402


def main() -> int:
    out = ROOT / "frontend" / "openapi.json"
    out.write_text(json.dumps(create_app().openapi(), indent=2, sort_keys=True) + "\n")
    print(f"wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
