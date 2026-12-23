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
| [User guide](docs/user_guide.md) | How to use the eight workspaces |
| [Model card](docs/model_card.md) · [Detector card](docs/detector_card.md) | Intended use, data, metrics and limitations of the two models |
| [Case studies](docs/case_studies.md) | The detector's most extreme real episodes, against public sources |
| [Demo script](docs/demo.md) | The 15-minute demonstration, with backup screenshots |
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
| H · Dashboard | Research terminal styled after [design.md](design.md): collapsible sidebar, status footer, shared badges and panels. **Built:** Market Scanner, Asset Research, Market Surveillance (alerts with layer, feature and rule evidence), Predictive Research (reliability rule, metrics, reliability diagrams, confusion matrix, coverage, walk-forward history), Decision Intelligence (rationale and every BUY condition), Overview (coverage, decisions, alerts, model health, breadth, latest backtest), Risk & Exposure (sizing calculator, volatility / ATR / drawdown history, simulated portfolio with limit checks), Backtesting (run form with job progress, equity vs benchmark, drawdown, statistics, cost sensitivity, trades on the price chart, trade log) and a public landing page at `/`. All 8 workspaces are built |
| D · Calibration and abstention | **Built**: calibration on 2021–22, reliability rule, seven abstention reasons, coverage curve |
| E · Decision engine | **Built**: rules in plan order, reason codes, explanations; thresholds chosen on validation (θ 0.45, δ 0.10, ρ_min 0.5%) ([engine](docs/decision_engine.md)) |
| API | Health, assets, ingest jobs, data quality, OHLCV, indicators, anomalies, predictions, signals (per asset and scanner), risk (per asset and portfolio), models, backtests, prediction history, model evaluation and overview: all 23 planned endpoints (see `/docs`) |
| F · Risk | **Built**: ATR stops and targets, fixed-fractional sizing, portfolio exposure, open risk, volatility, limits ([risk](docs/backtesting.md)) |
| Testing and reproducibility | Unit and API tests (coverage gate: core ≥ 80%), an E2E pipeline test, real-browser E2E checks of every workspace (`scripts/e2e.sh`), and `scripts/reproduce.py`, which rebuilds the active models bit for bit from their snapshot |
| G · Backtesting | **Built**: event-driven engine, walk-forward predictions, bootstrap Sharpe CI, deflated Sharpe, cost sensitivity, random baseline, backtest API. As designed the system makes no trades (no fold is reliable); over 6.5 out-of-sample years (2016 to mid-2022) the gate-off research variant loses 10.1% vs +632% buy-and-hold; on the locked test period (2022-07 to 2026-12) it returns +0.1% vs +94% ([final report](docs/final_report/final_report.md)) |

## Requirements

- Python 3.11+ (developed on 3.12) and [uv](https://docs.astral.sh/uv/) (or plain `pip`)
- Node 20+
- macOS only: `brew install libomp` (the OpenMP runtime XGBoost needs)

## Setup

```bash
# Backend
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv -e '.[dev]'      # notebooks too: '.[dev,research]'
# exact versions the results were produced with (optional):
# uv pip install --python .venv -r requirements.lock
cd ..

# Frontend
cd frontend && npm install && cd ..

# Data, models and walk-forward predictions in one go (~6 min; --offline replays a local snapshot)
scripts/bootstrap.sh
```

`scripts/bootstrap.sh` runs the six steps in order (database, download, tuning, calibration,
thresholds, walk-forward); each is also a command of its own ([development guide](docs/development.md)).

## Run

```bash
scripts/dev.sh        # backend on http://localhost:8000, landing page on http://localhost:5173, workspaces under /app
```

- API docs: http://localhost:8000/docs
- Health: http://localhost:8000/api/v1/health

Refresh market data at any time with `scripts/ingest.py`. Only finished trading sessions are
stored, so running it during US market hours stores data up to the previous close. See
`--help` for single symbols, date ranges and offline CSV sources.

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
| `scripts/` | `bootstrap.sh` (fresh clone → ready), `init_db.py`, `ingest.py`, `dev.sh`, `check.sh`, `e2e.sh` (real-browser checks), `reproduce.py`, `benchmark.py`, `export_openapi.py` |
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
