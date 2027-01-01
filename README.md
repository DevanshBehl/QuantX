# QUANTX

**AI-powered market intelligence and probabilistic trading system: a university capstone.**
Detects price/volume anomalies, estimates calibrated UP / DOWN / SIDEWAYS probabilities, and turns
them into explained BUY / SELL / HOLD / NO TRADE decisions, tested on **simulated** trades.

> **Disclaimer:** QUANTX is not investment advice. It does not trade real money or connect to any
> broker. Anomaly alerts are statistical signals, **not proof of market manipulation**. Model
> probabilities are estimates whose reliability is measured empirically, not guarantees.

## Documentation. 


| | |
|---|---|
| [Final report](docs/final_report/final_report.md) | What was built, how it was evaluated, the results and the limitations |
| [User guide](docs/user_guide.md) | How to use the ten workspaces |
| [Model card](docs/model_card.md) · [Detector card](docs/detector_card.md) | Intended use, data, metrics and limitations of the two models |
| [Case studies](docs/case_studies.md) | The detector's most extreme real episodes, against public sources |
| [Demo script](docs/demo.md) | The 16-minute demonstration, with backup screenshots |
| [Architecture](docs/architecture.md) | How the system fits together |
| [Data pipeline](docs/data_pipeline.md) | Where the data comes from and every rule applied to it |
| [What the data shows](docs/data_analysis.md) | Key findings from the exploratory analysis |
| [Indicators](docs/indicators.md) | RSI, MACD, moving averages, Bollinger Bands, ATR |
| [Features, labels, splits](docs/features.md) | The modelling dataset: 32 features, UP/DOWN/SIDEWAYS labels, leak-free splits |
| [Direction models](docs/models.md) | Climatology, logistic regression and XGBoost: training, scoring, saved models, first results |
| [Anomaly detector](docs/detector.md) | The three layers, the 0–100 score, its evaluation, and what OHLCV-only detection cannot show |
| [Risk and backtesting](docs/backtesting.md) | Stops, sizing, portfolio limits, the backtest engine and its execution rules |
| [Decision engine](docs/decision_engine.md) | BUY / SELL / HOLD / NO TRADE, expected return, stops and sizing, chosen thresholds |
| [Database](docs/database.md) | The tables and what they hold |
| [Configuration](docs/configuration.md) | Every setting explained |
| [Design decisions](docs/decisions.md) | What was chosen, what else was considered, and why |
| [Development guide](docs/development.md) | Setup, commands, tests, workflow |

The full specification is [`plan.md`](plan.md).

## Status

| Module | State |
|---|---|
| A · Market data ingestion | **Done**: 26 assets, ~108k daily bars (2010 → today), hashed snapshots |
| Features | **Done**: indicators, 32 scale-free features, vol-scaled labels (h = 5, k = 0.5), purged and embargoed splits, pooled dataset of ~106k usable rows; EDA ([notebook](ml/notebooks/01_eda.ipynb)) |
| C · Direction prediction | **Built**: climatology, logistic regression and XGBoost, tuned by walk-forward CV, calibrated (sigmoid), saved and registered ([results](docs/models.md#calibration-and-abstention-week-7)); not yet reliable (ECE 0.064 > 0.05), so forecasts abstain |
| B · Anomaly detection | **Built**: Layers 1–3, the 0–100 Suspicious Activity Score, alerts with explanations, evaluated on injected events: recall 0.94 at 0.47 alerts per asset-year ([evaluation](docs/detector.md#evaluation-week-7)) |
| H · Dashboard | Research terminal styled after [design.md](design.md): collapsible sidebar, status footer, shared badges and panels. **Built:** Market Scanner, Asset Research, Market Surveillance (alerts with layer, feature and rule evidence), Predictive Research (reliability rule, metrics, reliability diagrams, confusion matrix, coverage, walk-forward history), Decision Intelligence (rationale and every BUY condition), Overview (coverage, decisions, alerts, model health, breadth, latest backtest), Risk & Exposure (sizing calculator, volatility / ATR / drawdown history, simulated portfolio with limit checks), Backtesting (run form with job progress, equity vs benchmark, drawdown, statistics, cost sensitivity, trades on the price chart, trade log) and a public landing page at `/`. Market Indices (index tracking, unusual moves, experimental fund estimates). All 9 workspaces are built |
| D · Calibration and abstention | **Built**: calibration on 2021–22, reliability rule, seven abstention reasons, coverage curve |
| E · Decision engine | **Built**: rules in plan order, reason codes, explanations; thresholds chosen on validation (θ 0.45, δ 0.10, ρ_min 0.5%) ([engine](docs/decision_engine.md)) |
| API | Health, assets, ingest jobs, data quality, OHLCV, indicators, anomalies, predictions, signals (per asset and scanner), risk (per asset and portfolio), models, backtests, prediction history, model evaluation and overview: all 23 planned endpoints (see `/docs`) |
| F · Risk | **Built**: ATR stops and targets, fixed-fractional sizing, portfolio exposure, open risk, volatility, limits ([risk](docs/backtesting.md)) |
| Testing and reproducibility | Unit and API tests (coverage gate: core ≥ 80%), an E2E pipeline test, real-browser E2E checks of every workspace (`scripts/e2e.sh`), and `scripts/reproduce.py`, which rebuilds the active models bit for bit from their snapshot |
| G · Backtesting | **Built**: event-driven engine, walk-forward predictions, bootstrap Sharpe CI, deflated Sharpe, cost sensitivity, random baseline, backtest API. As designed the system makes no trades (no fold is reliable); over 6.5 out-of-sample years (2016 to mid-2022) the gate-off research variant loses 10.1% vs +632% buy-and-hold; on the locked test period (2022-07 to 2026-12) it returns +0.1% vs +94% ([final report](docs/final_report/final_report.md)) |

## Quick start with Docker

The fastest way to run the whole project. All it needs is [Docker](https://docs.docker.com/get-docker/)
with Compose v2: no Python or Node on the host.

```bash
git clone <repository-url> quantx && cd quantx

# 1. First time only: create the database, download the data and train the models (~6–10 min)
docker compose --profile setup run --rm setup

# 2. Start the API and the dashboard
docker compose up -d --build
```

| What | Where |
|---|---|
| Landing page | http://localhost:8080 |
| Research workspaces | http://localhost:8080/app |
| API docs (Swagger) | http://localhost:8000/docs |
| Health check | http://localhost:8000/api/v1/health |

The containers:

| Service | What it runs |
|---|---|
| `backend` | FastAPI on port 8000, from `docker/backend.Dockerfile` (Python 3.12, dependencies held to the versions in `backend/requirements.lock`) |
| `frontend` | The production build of the dashboard, served by nginx on port 8080. nginx also forwards `/api` to the backend (`docker/nginx.conf`) |
| `setup` | A one-off job, not a server: `scripts/bootstrap.sh`, the full setup and training pipeline described below. It runs only when called with `--profile setup` |

The database (`data/`), trained models (`ml/artifacts/`), data snapshots (`ml/datasets/`) and
evaluation reports (`ml/evaluation/`) are **mounted from the repository folders**. They survive
rebuilds and are shared with a local installation. `config/` is mounted read-only, so edits to
`config/default.yaml` take effect on the next restart.

Everyday Docker commands:

```bash
docker compose ps                                     # status
docker compose logs -f backend                        # API logs
docker compose down                                   # stop (data and models are kept)
docker compose --profile setup run --rm setup --offline   # retrain from the newest local snapshot, no download
docker compose run --rm backend python ../scripts/ingest.py   # refresh market data
docker compose run --rm backend python ../scripts/ingest.py --indices   # refresh market indices
docker compose run --rm backend python ../scripts/ingest.py --funds   # refresh index funds outside the US
docker compose run --rm backend python ../scripts/ingest.py --currencies   # refresh exchange rates
docker compose run --rm backend python ../ml/training/tune_models.py --trials 5   # any single training step
QUANTX_API_PORT=8001 QUANTX_WEB_PORT=8081 docker compose up -d   # other host ports
```

Notes:
- **Re-running setup on an existing installation registers and activates new model versions** in
  the same database. Back up `data/` and `ml/artifacts/` first if you want to keep the current ones.
- Model versions trained in Docker end in `-nogit` instead of a commit hash, because `.git` is
  not copied into the image.
- On Linux, files the containers write into the mounted folders are owned by root.

## Installation (local, without Docker)

Requirements:
- Python 3.11+ (developed on 3.12) and [uv](https://docs.astral.sh/uv/) (or plain `pip`)
- Node 20+
- macOS only: `brew install libomp` (the OpenMP runtime XGBoost needs)
- About 1 GB of disk for the environments, data and models

```bash
git clone <repository-url> quantx && cd quantx

# Backend: a virtualenv in backend/.venv (every script expects it there)
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv -e '.[dev]'      # add the notebooks with '.[dev,research]'
# or the exact versions every result was produced with:
# uv pip install --python .venv -r requirements.lock && uv pip install --python .venv --no-deps -e .
cd ..

# Frontend
cd frontend && npm install && cd ..

# Optional: settings (defaults work as they are; no secrets are needed)
cp .env.example backend/.env
```

Without uv: `python3.12 -m venv backend/.venv && backend/.venv/bin/pip install -e 'backend[dev]'`.

## Setup and training

One command takes a fresh clone to a working research environment (~6 min on a laptop):

```bash
scripts/bootstrap.sh            # downloads the data from Yahoo Finance
scripts/bootstrap.sh --offline  # or: replays the newest snapshot in ml/datasets/snapshots/ (no network)
```

It runs these six steps in order. Each is also a command of its own (run from the repository root,
with `PY=backend/.venv/bin/python`):

| # | Step | Command | What it does | Time |
|---|---|---|---|---|
| 1 | Database | `$PY scripts/init_db.py` | Creates the SQLite database `data/quantx.db` and its tables | 1 s |
| 2 | Market data | `$PY scripts/ingest.py` | Downloads daily OHLCV for the 26 assets in `config/default.yaml` (2010 → today), cleans and validates every bar, stores them and writes a hashed snapshot to `ml/datasets/snapshots/<date>/` | 2–5 min |
| 3 | Model training | `$PY ml/training/tune_models.py` | Builds the 32 features and the UP / SIDEWAYS / DOWN labels from the snapshot, tunes logistic regression and XGBoost with walk-forward cross-validation on the training years, fits the final models and registers them with their snapshot hash | ~5 min |
| 4 | Calibration | `$PY ml/training/calibrate_models.py` | Calibrates each model on the 2021–22 holdout (sigmoid / isotonic), applies the reliability rule and activates the best model | ~1 min |
| 5 | Decision thresholds | `$PY ml/training/select_thresholds.py` | Reports the BUY / SELL thresholds chosen on validation data | ~15 s |
| 6 | Walk-forward predictions | `$PY ml/training/walk_forward.py` | Refits a model for every year from 2016, each trained only on earlier years. These out-of-sample forecasts drive the backtests and the forecast history | ~20 s |

Useful options:
- `ingest.py --symbols SPY AAPL --start 2015-01-01`: some assets or dates only. With
  `--provider csv --csv-dir <folder>` it reads local CSV files instead of downloading.
- `tune_models.py --trials 5`: a quick training run. `--no-save` prints results without registering.
- `calibrate_models.py --no-save`: shows calibration and reliability without activating anything.
- `ml/training/train_baselines.py`: the untuned first fit, for comparison.
- `ml/experiments/volatility.py`: the volatility forecast for all assets and funds (needs the funds snapshot too).
- `ml/experiments/global_funds.py`: the separate experimental model for index funds outside the US (run `scripts/ingest.py --funds` first).

Evaluation and reproducibility:
- `$PY ml/evaluation/detector_eval.py`: evaluates the anomaly detector on injected events.
- `$PY ml/evaluation/backtest_report.py`: backtests the development period.
- `$PY scripts/reproduce.py`: rebuilds the active model from its snapshot and checks it is identical.
- `ml/evaluation/evaluate_final.py` runs the **locked test-split evaluation**. Without `--confirm`
  it is a dry run. The real run happens once and has already been done (2026-12-23); the script
  refuses a second run.

Training never reads the locked test split (July 2022 onwards). The data, splits and models are
described in [features](docs/features.md), [models](docs/models.md) and
[decision engine](docs/decision_engine.md).

## Run (local)

```bash
scripts/dev.sh        # backend on http://localhost:8000, landing page on http://localhost:5173, workspaces under /app
```

- API docs: http://localhost:8000/docs
- Health: http://localhost:8000/api/v1/health

Refresh market data at any time with `scripts/ingest.py`. Only finished trading sessions are
stored, so running it during US market hours stores data up to the previous close.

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
| `docker-compose.yml`, `docker/` | The containerised setup: backend and frontend images, nginx config |
| `scripts/` | `bootstrap.sh` (fresh clone → ready), `init_db.py`, `ingest.py`, `diary.py` (daily forecast diary), `dev.sh`, `check.sh`, `e2e.sh` (real-browser checks), `reproduce.py`, `benchmark.py`, `export_openapi.py` |
| `ml/training/` | `train_baselines.py` (untuned first fit), `tune_models.py` (walk-forward tuning, final models, registry), `calibrate_models.py` (calibration, reliability, activation), `select_thresholds.py` (decision thresholds on validation) |
| `frontend/e2e/` | Real-browser end-to-end checks (run by `scripts/e2e.sh`) |
| `docs/` | Project documentation (see above) |

Configuration can be overridden with environment variables. See [`.env.example`](.env.example).

## Team workflow

- **Branches:** `main` is always green. Work on `feat/<module>-<topic>`, `fix/<topic>` or
  `docs/<topic>` (e.g. `feat/data-yfinance-provider`).
- **Pull requests:** small and single-purpose, at least one reviewer, and `scripts/check.sh` passes
  before review. Name the plan section the PR implements (e.g. "plan §8 Module A cleaning rules").
- **Docs:** a change in behaviour updates its document in `docs/` in the same PR; a departure
  from `plan.md` gets an entry in `docs/decisions.md`.
- **Commits:** imperative mood, e.g. `Add OHLC validation rules`.
- **Results:** never tune on the test split. Every model and backtest records the data snapshot hash.
  Suspiciously good results get a leakage review before anyone celebrates.
