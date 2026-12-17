# QUANTX

**AI-powered market intelligence and probabilistic trading system: a university capstone.**
Detects price/volume anomalies, estimates calibrated UP / DOWN / SIDEWAYS probabilities, and turns
them into explained BUY / SELL / HOLD / NO TRADE decisions, tested on **simulated** trades.

> **Disclaimer:** QUANTX is not investment advice. It does not trade real money or connect to any
> broker. Anomaly alerts are statistical signals, **not proof of market manipulation**. Model
> probabilities are estimates whose reliability is measured empirically, not guarantees.

The full design is in [`plan.md`](plan.md). Status: **Week 1 (P1 setup) done.** Next: data
ingestion (Weeks 2–3).

## Requirements

- Python 3.11+ (developed on 3.12) and [uv](https://docs.astral.sh/uv/) (or plain `pip`)
- Node 20+
- macOS only: `brew install libomp` (the OpenMP runtime XGBoost needs)

## Setup

```bash
# Backend
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv -e '.[dev]'      # or: pip install -r requirements.txt -e .
cd ..
backend/.venv/bin/python scripts/init_db.py      # creates data/quantx.db

# Frontend
cd frontend && npm install && cd ..
```

## Run

```bash
scripts/dev.sh        # backend on http://localhost:8000, dashboard on http://localhost:5173
```

- API docs: http://localhost:8000/docs
- Health: http://localhost:8000/api/v1/health

## Check

```bash
scripts/check.sh      # ruff, mypy, pytest + coverage, eslint, tsc, vite build, vitest
```

All tests run offline. Tests that hit Yahoo are marked `@pytest.mark.network` and skipped by default
(`pytest -m network` to run them).

## Layout

| Path | Contents |
|---|---|
| `backend/app/` | FastAPI app. One package per module: `data` (A), `manipulation` (B), `prediction` (C, D), `decision` (E), `risk` (F), `backtesting` (G), plus `features`, `database`, `services`, `api`, `core` |
| `frontend/` | React + TypeScript + Tailwind dashboard (Module H) |
| `ml/` | Notebooks, training and evaluation scripts, model artifacts. Imports `backend/app`, so the logic exists only once |
| `config/default.yaml` | Every tunable parameter (universe, dates, thresholds, costs, risk) |
| `scripts/` | `init_db.py`, `dev.sh`, `check.sh` |
| `tests/e2e/` | Cross-module end-to-end tests |
| `docs/` | Model card, detector card, case studies, final report |

Configuration can be overridden with environment variables. See [`.env.example`](.env.example).

## Team workflow

- **Branches:** `main` is always green. Work on `feat/<module>-<topic>`, `fix/<topic>` or
  `docs/<topic>` (e.g. `feat/data-yfinance-provider`).
- **Pull requests:** small and single-purpose, at least one reviewer, and `scripts/check.sh` passes
  before review. Name the plan section the PR implements (e.g. "plan §8 Module A cleaning rules").
- **Commits:** imperative mood, e.g. `Add OHLC validation rules`.
- **Results:** never tune on the test split. Every model and backtest records the data snapshot hash.
  Suspiciously good results get a leakage review before anyone celebrates.
