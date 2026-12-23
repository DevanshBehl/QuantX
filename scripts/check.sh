#!/usr/bin/env bash
# Every check from plan.md §21 that exists so far. Run before opening a PR.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

echo "== backend: ruff, mypy, pytest"
cd "$ROOT/backend"
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy app
.venv/bin/python -m pytest --cov --cov-report=term-missing:skip-covered
echo "== coverage gate: core modules ≥ 80% (plan §6)"
.venv/bin/coverage report --fail-under=80 \
  --include='app/features/*,app/manipulation/*,app/decision/*,app/risk/*,app/backtesting/*' | tail -1

echo "== frontend: eslint, tsc + build, vitest"
cd "$ROOT/frontend"
npm run lint
npm run build
npm test
