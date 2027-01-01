#!/usr/bin/env bash
# From a fresh clone to a working research environment, in one command (plan P10: the demo runs
# from a clean clone in under 15 minutes). Run after installing the backend and frontend
# (README "Setup"):
#
#   scripts/bootstrap.sh            # database, data, models, thresholds report, walk-forward
#   scripts/bootstrap.sh --offline  # no download: replay the newest local snapshot into the database
#
# Steps (each is also a command of its own, see docs/development.md):
#   1. create the database                       scripts/init_db.py
#   2. download the asset universe (~2–5 min)    scripts/ingest.py
#   3. tune and fit the models (~4 min)          ml/training/tune_models.py
#   4. calibrate, judge reliability, activate    ml/training/calibrate_models.py
#   5. report the decision thresholds            ml/training/select_thresholds.py
#   6. walk-forward predictions for backtests    ml/training/walk_forward.py
# The locked test split is not read (that is ml/evaluation/evaluate_final.py, once).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# QUANTX_PYTHON overrides the interpreter (the Docker setup service uses the image's python)
PY="${QUANTX_PYTHON:-$ROOT/backend/.venv/bin/python}"
command -v "$PY" >/dev/null || { echo "No backend virtualenv: follow README 'Setup' first."; exit 2; }
cd "$ROOT"

start=$(date +%s)
step() { echo; echo "== [$(( $(date +%s) - start ))s] $*"; }

step "1/6 database";        "$PY" scripts/init_db.py
if [ "${1:-}" = "--offline" ]; then
  snap="$(ls -d ml/datasets/snapshots/20*/ 2>/dev/null | sort | tail -1)"
  [ -n "$snap" ] || { echo "No local snapshot; run without --offline."; exit 2; }
  step "2/6 data: replaying the local snapshot $snap"
  "$PY" scripts/ingest.py --provider csv --csv-dir "$snap" --no-snapshot
else
  step "2/6 data download";  "$PY" scripts/ingest.py
  # tracking only: a failed index download must not stop the setup
  "$PY" scripts/ingest.py --indices || echo "Some indices failed; retry with scripts/ingest.py --indices."
  "$PY" scripts/ingest.py --funds || echo "Some funds failed; retry with scripts/ingest.py --funds."
  "$PY" scripts/ingest.py --currencies || echo "Some exchange rates failed; retry with scripts/ingest.py --currencies."
fi
step "3/6 model tuning";     "$PY" ml/training/tune_models.py
step "4/6 calibration";      "$PY" ml/training/calibrate_models.py
step "5/6 thresholds";       "$PY" ml/training/select_thresholds.py
step "6/6 walk-forward";     "$PY" ml/training/walk_forward.py
if ls -d ml/datasets/snapshots/funds/20*/ >/dev/null 2>&1; then
  step "extra: global funds"; "$PY" ml/experiments/global_funds.py || echo "The fund experiment failed; the rest of QUANTX does not need it."
fi
echo; echo "Ready in $(( $(date +%s) - start ))s. Start the app with scripts/dev.sh."
