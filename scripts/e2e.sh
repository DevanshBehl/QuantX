#!/usr/bin/env bash
# End-to-end run: the real backend and the production frontend build, in a real headless Chrome.
#
#   scripts/e2e.sh
#
# Never touches the real database: it snapshots data/quantx.db into a temporary folder and starts
# the API against that copy (QUANTX_DB_PATH), so runs created by the test disappear afterwards.
# Needs an ingested database, an active model, walk-forward predictions and Google Chrome
# (or set CHROME_PATH). E2E_SCREENSHOTS=<folder> also saves a screenshot of every workspace
# (the demo's backup slides, docs/final_report/screenshots).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DB="$ROOT/data/quantx.db"
API_PORT="${E2E_API_PORT:-8765}"
WEB_PORT="${E2E_WEB_PORT:-4174}"

[ -f "$DB" ] || { echo "No database at $DB: ingest data first (scripts/ingest.py)."; exit 2; }
for port in "$API_PORT" "$WEB_PORT"; do
  if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port $port is already in use; free it or set E2E_API_PORT / E2E_WEB_PORT."; exit 2
  fi
done

WORK="$(mktemp -d "${TMPDIR:-/tmp}/quantx-e2e.XXXXXX")"
API_PID=""; WEB_PID=""
cleanup() {
  for pid in $API_PID $WEB_PID; do kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; done
  rm -rf "$WORK"
}
trap cleanup EXIT

echo "== copying the database to $WORK"
sqlite3 "$DB" ".backup '$WORK/quantx.db'"

echo "== backend on :$API_PORT (against the copy)"
# `exec` makes the recorded PID the server itself, so cleanup really stops it
(cd "$ROOT/backend" && QUANTX_DB_PATH="$WORK/quantx.db" QUANTX_LOG_LEVEL=WARNING \
  exec .venv/bin/uvicorn app.main:app --port "$API_PORT" >"$WORK/api.log" 2>&1) &
API_PID=$!

echo "== frontend build, served on :$WEB_PORT"
(cd "$ROOT/frontend" && npm run build >"$WORK/build.log" 2>&1)
(cd "$ROOT/frontend" && QUANTX_API="http://localhost:$API_PORT" \
  exec node_modules/.bin/vite preview --port "$WEB_PORT" --strictPort >"$WORK/web.log" 2>&1) &
WEB_PID=$!

for _ in $(seq 1 60); do
  curl -sf "http://localhost:$API_PORT/api/v1/health" >/dev/null && curl -sf "http://localhost:$WEB_PORT/" >/dev/null && break
  sleep 1
done
curl -sf "http://localhost:$WEB_PORT/api/v1/health" >/dev/null || { echo "servers did not start"; tail -20 "$WORK"/*.log; exit 1; }

echo "== browser checks"
E2E_BASE_URL="http://localhost:$WEB_PORT" E2E_ARTIFACTS="$ROOT/frontend/e2e/artifacts" \
  node "$ROOT/frontend/e2e/browser.mjs"
