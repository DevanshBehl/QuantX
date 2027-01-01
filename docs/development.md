# Development guide

## Setup

Requirements: Python 3.11+ (developed on 3.12), [uv](https://docs.astral.sh/uv/), Node 20+.
On macOS also `brew install libomp` (the OpenMP runtime XGBoost needs).

```bash
# Backend
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv -e '.[dev]'            # add ,research for notebooks: '.[dev,research]'
# to reproduce results exactly, pin every package first: uv pip install --python .venv -r requirements.lock
cd ..

# Database and data
backend/.venv/bin/python scripts/init_db.py      # creates data/quantx.db
backend/.venv/bin/python scripts/ingest.py       # downloads the universe (~2–5 min)

# Frontend
cd frontend && npm install && cd ..
```

`backend/requirements.txt` pins exact versions of every dependency (generated with
`uv pip compile`). Install from it when you need the exact environment the results were produced
with.

## Everyday commands

| Task | Command |
|---|---|
| Run backend + dashboard | `scripts/dev.sh` → http://localhost:5173 (landing page; workspaces under /app; API on :8000, docs at :8000/docs) |
| Run everything in Docker | `docker compose --profile setup run --rm setup` (first time), then `docker compose up -d --build` → http://localhost:8080 (README "Quick start with Docker") |
| Every check before a PR | `scripts/check.sh` |
| Backend tests | `cd backend && .venv/bin/python -m pytest` |
| One test file, verbose | `.venv/bin/python -m pytest tests/test_data_cleaning.py -v` |
| Tests that call Yahoo | `.venv/bin/python -m pytest -m network` |
| Lint / format / types | `.venv/bin/ruff check .` · `.venv/bin/ruff format .` · `.venv/bin/mypy app` |
| Frontend tests / build | `cd frontend && npm test` · `npm run build` |
| Regenerate API types | `npm run gen:api` (backend must be running) |
| Refresh market data | `backend/.venv/bin/python scripts/ingest.py` |
| Train and compare the direction models (untuned) | `backend/.venv/bin/python ml/training/train_baselines.py` (`--no-save` to only print) |
| Tune, fit and register the direction models | `backend/.venv/bin/python ml/training/tune_models.py` (~5 min; `--trials 5` for a quick run) |
| Calibrate, judge reliability, register and activate | `backend/.venv/bin/python ml/training/calibrate_models.py` (~1 min; `--no-save` to only print) |
| Evaluate the anomaly detector | `backend/.venv/bin/python ml/evaluation/detector_eval.py` (~1 min) |
| Choose the decision thresholds on validation | `backend/.venv/bin/python ml/training/select_thresholds.py` (~15 s) |
| Walk-forward predictions (needed by backtests and `/predictions/{symbol}/history`) | `backend/.venv/bin/python ml/training/walk_forward.py` |
| Backtest the development period | `backend/.venv/bin/python ml/evaluation/backtest_report.py` (~35 s) |
| Measure the performance targets | `backend/.venv/bin/python scripts/benchmark.py` → docs/performance.md (~20 s) |
| Fresh clone → data, models, walk-forward (~6 min) | `scripts/bootstrap.sh` (`--offline` replays the newest local snapshot instead of downloading) |
| End-to-end run in a real browser | `scripts/e2e.sh` (~1 min; uses a copy of the database, needs Chrome; failure screenshots in `frontend/e2e/artifacts/`) |
| Reproduce a model from its snapshot | `backend/.venv/bin/python scripts/reproduce.py [--version V]` (exit 0 = identical) |
| Final evaluation, dry run (reads nothing from the test split) | `backend/.venv/bin/python ml/evaluation/evaluate_final.py` |
| Final evaluation, the one real run | `... evaluate_final.py --confirm` → `ml/evaluation/final/` (refuses a second run) |
| Regenerate the frontend's API types after a backend change | `backend/.venv/bin/python scripts/export_openapi.py && (cd frontend && npm run gen:api)` |
| Open the notebooks | `backend/.venv/bin/jupyter lab ml/notebooks` |
| Re-run a notebook in place | `backend/.venv/bin/jupyter nbconvert --to notebook --execute --inplace ml/notebooks/01_eda.ipynb` |

## Tests

| File | Covers |
|---|---|
| `test_config.py` | The config file loads; invalid configs are rejected |
| `test_database.py` | All tables exist; WAL and foreign keys on; constraints reject bad rows |
| `test_api_health.py` | Health endpoint, error envelope, request IDs, OpenAPI |
| `test_data_providers.py` | Normalization and time zones; yfinance request, retries, errors (mocked); CSV provider |
| `test_data_sessions.py` | When a daily bar counts as final, per exchange |
| `test_data_cleaning.py` | One test per cleaning rule, plus property-based invariants |
| `test_data_snapshot.py` | Exact round trip, hash stability, tamper detection, same-day merge, snapshot loader |
| `test_ingest_service.py` | Full pipeline on a temporary database: idempotency, window replacement, failure isolation, unfinished sessions, CLI |
| `test_indicators.py` | Each indicator vs. a textbook loop and the `ta` library; warm-up; edge cases; no look-ahead; scale invariance |
| `test_market_features.py` | Feature definitions; no look-ahead; price and volume scale invariance; warm-up; gaps; zero volume; SPY as-of join |
| `test_labels.py` | Labels by hand (fixed and vol-scaled); τ uses only the past; gaps; last h rows unlabelled |
| `test_splits.py` | Split boundaries, purge, embargo (incl. weekends), the locked test split, walk-forward folds |
| `test_feature_pipeline.py` | The pooled dataset: flags, usable rows, latest rows, crypto weekends, end-to-end no look-ahead |
| `test_metrics.py` | Log loss, Brier, ECE by hand; calibrated vs. overconfident forecasts; input validation |
| `test_models.py` | Climatology, logistic regression and XGBoost; training on train only; early stopping off validation; artifact round trip reproduces predictions exactly |
| `test_zscores.py` | Robust z by hand; current bar excluded; robustness to outliers; no look-ahead; scale invariance; gaps; z*, S_z and the empirical reference |
| `test_rules.py` | Each rule R1–R6 on a constructed case; pattern labels only after the reversal; no look-ahead; scale invariance |
| `test_isolation_synthetic.py` | Isolation Forest fitted on its window only, percentiles, seeding, year-by-year refit; the pump-and-dump injector's shape and validity |
| `test_tuning_registry.py` | Search ranges; every trial recorded; walk-forward folds stay in train + val; reproducible tuning; registry register / activate / load |
| `test_calibration.py` | Calibrated probabilities sum to 1; isotonic monotone; calibration repairs an overconfident model; calibrator never sees its holdout; reliability rule and bootstrap bands; every abstention reason; feature ranges; coverage curve |
| `test_scoring.py` | Tail mapping; SAS combination and missing-layer weights; category boundaries; episodes; injected pump ≥ 65 with its pattern; quiet series low; forests use only earlier years; alert payload names every fired rule |
| `test_decision.py` | Decision truth table: every NO TRADE gate and its order, BUY / SELL, each HOLD reason, RSI guards, exact thresholds, moderate-risk sizing, crypto costs; expected return by hand; stops and sizing; random inputs never break the rules |
| `test_api_market.py` | OHLCV ranges and limits; indicators with correct warm-up; data quality; adding an asset and ingest jobs with a fake provider (success, failure, 409); anomaly scores and alerts per asset; universe scan; 424 without enough history |
| `test_backtest_engine.py` | Next-open fills (never same day); sizing; time exit; stop-first when both hit; gap-through stop at the open; targets; SELL exits; HOLD keeps stops; exact costs; equity = cash + positions; liquidity, position and exposure limits; crypto fractions; future prices never change the past; buy-and-hold vs. analytic return; Sharpe, Sortino, profit factor, drawdown, volatility by hand |
| `test_api_trading.py` | Predictions (sum to 1, abstention, in-sample flag, horizon mismatch, no active model → 503); signals (unreliable model → NO TRADE, scanner counts, threshold overrides); risk levels and sizing bounds; portfolio exposure, cash, breaches, validation; overview with and without an active model |
| `test_walk_forward_backtests.py` | Walk-forward folds use only earlier data and sum to 1; unreliable folds abstain; run files round trip; Sharpe CI contains the estimate, Lo SE by hand, deflated Sharpe falls with more trials; random signals keep BUY counts; the reliability gate stops trading; backtest API (202 → job done, results, paged trades, 404, validation, failure message); prediction history |
| `test_api_catalog.py` | `/assets` with date ranges and filters; `/models` with metrics; model detail; evaluation from the artifact (reliability verdict and misses, holdout periods, confusion matrix, curves; uncalibrated version → empty sections); unknown version → 404 envelope |
| `test_e2e_pipeline.py` | One flow through the public API on a temporary database: ingest job (fake provider) → data quality → OHLCV and indicators → registered model → predictions → NO TRADE signals → walk-forward run → backtest job, trades and periods → overview |
| `test_fund_strategies.py` | Fund strategies: decisions fill at the next close, costs, whole shares, no-volume days; rules use only past closes; agreement with an independent calculation; growth-gap interval; the endpoint and its errors |
| `test_volatility.py` | Volatility forecast: no look-ahead, gaps, locked test split, the formula learns persistence, fallback where it failed, the endpoint |
| `test_diary.py` | Forecast diary: deadlines per market, late and missed sessions, no later prices used, scores by hand, rows that cannot change, the main database untouched, retries, one run at a time, the endpoint |
| `test_fx.py` | Exchange rates: date correction, wrong days dropped, no stale rates; conversion between any two currencies; mixed portfolios; index comparison in one currency |
| `test_final_evaluation.py` | The one-time unlock (pre-registration, lock, refused rerun, recorded acknowledged rerun); test rows only through `confirm_final`; models and climatology on test rows; climatology from development labels only; objective O3; walk-forward and detector sections |
| Frontend `e2e/browser.mjs` | Real headless Chrome (via `scripts/e2e.sh`): landing CTA; all 10 workspaces at 1280 and 768 px with no sideways scrolling and no page errors; index alerts and fund estimates; scanner sorting; exploratory thresholds; sizing and simulated portfolio; a backtest submitted with the real button and followed to completion |
| Frontend `src/test/` | Landing page (CTAs, sections, illustrative label, limitation note, mobile menu); App shell (10 workspaces in design order, collapsible navigation, breadcrumb, not-found, disclaimer, offline state); Overview (KPIs, model health, no-backtest state); Risk (sizing request with parameters, simulated portfolio body and limit breaches); Backtesting (form validation and test-period warning, starting a run, no-trade run with provenance, failed run); Scanner (filters and chips, sorting with missing values last, errors); Asset Research; Surveillance (evidence, rules fired, no “manipulation” claims, empty state); Predictive Research (abstention reasons, reliability rule checks); Decision Intelligence (NO TRADE rationale, BUY conditions, no execution controls); formatters; API client |

Principles:

- **Coverage gate.** `scripts/check.sh` fails if the core modules (features, detection, decision,
  risk, backtesting) drop below 80% line coverage, or the whole package below 90%.
- **Offline by default.** Yahoo is replaced by a fake in tests; the one real call is marked
  `network` and skipped unless asked for. Tests must pass on a train with no Wi-Fi.
- **Each test builds its own data** (`tests/helpers.py: make_bars`) and its own temporary
  database, so tests never depend on each other or on the real `data/quantx.db`.
- **Property-based tests** (Hypothesis) generate hundreds of random inputs to check rules that
  must *always* hold, for example "cleaning never outputs a bar with high < low".
- **Each rule in the docs has a test**, and each test name says which rule it checks.

Coverage target: ≥ 80% on the computation modules (currently well above that).

## Notebooks

Notebooks in `ml/notebooks/` are for analysis and explanation only. Anything that computes data
used elsewhere (cleaning, indicators, features, models) lives in `backend/app` and is imported,
so there is one implementation, and it is tested. Notebooks load data with
`load_snapshot()`, which verifies hashes, and print the snapshot ID at the top. They are
committed *with* their outputs so they can be read on GitHub without running them. Re-run one
after a new snapshot with the `nbconvert` command above.

## Workflow

- `main` is always green. Branch as `feat/<module>-<topic>`, `fix/<topic>` or `docs/<topic>`.
- Small, single-purpose pull requests with at least one reviewer. `scripts/check.sh` passes
  before review. The description names the plan section it implements.
- Commit messages in the imperative: `Add OHLC validation rules`.
- A code change that alters behaviour updates the matching document in `docs/` in the same PR.
- Design choices that differ from `plan.md` get an entry in [decisions.md](decisions.md).
- Never tune anything on the test period. Results that look too good get a leakage review first.
