# Architecture

## What the system does

QUANTX takes daily market prices and answers three questions about each asset:

1. **Is something unusual happening?** An anomaly detector scores recent price and volume
   behaviour from 0 to 100 (Module B).
2. **Which way is the price likely to move over the next few days, and how sure are we?** A model
   gives probabilities for UP, DOWN and SIDEWAYS (Module C). Calibration then checks and adjusts
   those numbers so that, for example, "60% UP" really comes true about 60% of the time (Module D).
3. **What would a disciplined trader do?** A rule-based engine turns the probabilities, the
   anomaly score and trading costs into BUY / SELL / HOLD / NO TRADE (Module E). The risk module
   sizes the position (Module F). Every rule is then replayed over past years to measure how it
   would have done (Module G).

Everything is shown in a web dashboard (Module H). Nothing trades real money.

## Components

```mermaid
flowchart LR
    Y[(Yahoo Finance)] --> A
    C[(CSV files /<br/>snapshots)] --> A
    subgraph Backend [Backend: Python, FastAPI]
        A[A · Data ingestion] --> DB[(SQLite)]
        A --> S[(Snapshots<br/>CSV + SHA-256)]
        DB --> F[Features]
        F --> B[B · Anomaly detection]
        F --> P[C · Prediction] --> K[D · Calibration]
        B --> E[E · Decision engine]
        K --> E
        E --> R[F · Risk]
        R --> G[G · Backtesting]
        API[REST API /api/v1]
    end
    S -. training & backtests read only snapshots .-> P
    API --> UI[H · Dashboard<br/>React]
```

Three design rules shape the whole system:

- **No look-ahead.** A value computed for day *t* may only use data from day *t* or earlier. This
  is the most common way trading research fools itself, so it is enforced by automated tests,
  not by convention.
- **Reproducibility.** Training and backtests read frozen, hashed data snapshots rather than
  live downloads. Every model and backtest records which snapshot it used.
- **Honesty in the interface.** Data is labelled historical, model estimate or simulated. The
  date of the data is always shown. Anomaly alerts are called "suspicious patterns", never
  "manipulation".

## Layers

The backend is split into layers. Each layer calls only the layers below it.

| Layer | Folder | Responsibility | May use |
|---|---|---|---|
| API | `backend/app/api` | Parse and validate HTTP requests, shape responses. No business logic | services |
| Services | `backend/app/services` | One function per use case (ingest, analyse, backtest). The only layer that uses both the database and the computation modules | modules, repositories |
| Modules | `data`, `features`, `manipulation`, `prediction`, `decision`, `risk`, `backtesting` | Pure computation on DataFrames. No HTTP, and as little database access as possible | core |
| Repositories | `backend/app/database/repositories` | All SQL lives here | models |
| Core | `backend/app/core` | Configuration, errors, logging, constants | none |

Keeping computation free of HTTP and SQL means the same code runs from the API, from command-line
scripts, from notebooks (`ml/` imports `backend/app`), and from tests.

## Request and error conventions

- All endpoints live under `/api/v1`. Interactive documentation is at `/docs`. Built so far:
  `/health`, `/assets` (GET, POST), `/data/ingest`, `/jobs/{id}`, `/data/quality/{symbol}`,
  `/market/{symbol}/ohlcv`, `/analysis/{symbol}/indicators`, `/anomalies/{symbol}`,
  `/anomalies/scan`, `/predictions/{symbol}`, `/signals`, `/signals/{symbol}`,
  `/risk/{symbol}`, `/risk/portfolio`, `/models`, `/models/{version}`,
  `/models/{version}/evaluation`, `/backtests` (GET, POST),
  `/backtests/{run_id}`, `/backtests/{run_id}/trades`, `/predictions/{symbol}/history`, `/overview`, `/diary`. The frontend's types are
  generated from this API's OpenAPI schema (`scripts/export_openapi.py`, `npm run gen:api`). Background work (ingestion, backtests) runs as a job:
  a `jobs` row plus a FastAPI background task, polled at `/jobs/{id}`.
- Errors always use one envelope, so the frontend handles them in one place:

  ```json
  { "error": { "code": "ASSET_NOT_FOUND", "message": "Symbol 'XYZ' is not in the asset universe.", "details": {} } }
  ```

  Each error class in `app/core/exceptions.py` carries its HTTP status and code. For example,
  `ProviderError` maps to 502 and `InsufficientData` to 424.
- Every response carries an `X-Request-ID` header, and logs are JSON lines tagged with the same
  ID. One failing request can be traced through the logs.

## Frontend

React + TypeScript (strict) built with Vite, styled with Tailwind CSS. TanStack Query handles
fetching, caching and loading/error states. The visual design follows [`design.md`](../design.md):
the colour, type and spacing tokens are defined once in `frontend/src/index.css`, and named in
`frontend/src/theme/tokens.ts` for the chart libraries (Lightweight Charts for prices,
Recharts for statistics).

`services/apiClient.ts` converts the backend error envelope into an `ApiError`, so components
never parse error JSON themselves. The 10 workspaces are declared in one list
(`pages/registry.ts`, with design.md's names and order), and the sidebar, breadcrumb and router
are all built from it. They live under `/app`; `/` is the public landing page (design.md §5). Each
workspace is loaded on first visit (`React.lazy`), so the chart libraries are not part of the first download.

| Workspace | Route | State |
|---|---|---|
| Landing page | `/` | built |
| Overview | `/app` | built |
| Market Scanner | `/app/scanner` | built |
| Market Indices | `/app/indices/:symbol?` | built (indices: tracking only; funds outside the US: experimental estimates) |
| Asset Research | `/app/assets/:symbol` | built |
| Market Surveillance | `/app/surveillance/:symbol?` | built |
| Forecast Diary | `/app/diary` | built (reads `data/diary/summary.json`, written by `scripts/diary.py`) |
| Predictive Research | `/app/predictions/:symbol?` | built |
| Decision Intelligence | `/app/decisions/:symbol?` | built |
| Risk & Exposure | `/app/risk/:symbol?` | built |
| Backtesting | `/app/backtesting/:id?` | built |

Shared pieces: `components/layout` (sidebar, top bar, page header), `components/ui` (panel,
status / decision / category / SAS badges, probability bar, metrics, loading / empty / error
states, icons), `charts/` (price, SAS timeline, reliability diagram, probability history,
coverage), `lib/format.ts` (one place for number and date formatting) and `lib/glossary.ts`
(plain-language meanings of the backend's reason, rule and pattern codes). Every panel carries a
HISTORICAL / MODEL ESTIMATE / SIMULATED badge; missing values read "Not available", never 0.

In development, Vite forwards `/api` requests to the backend on port 8000, so the browser sees a
single origin.

## Where things live

```text
backend/app/
  core/          settings + typed config, exceptions, logging, constants
  data/          Module A: providers, normalization, cleaning, snapshots, snapshot loader
  features/      indicators, market_features (32 features), labels, splits, feature_pipeline
  database/      ORM models, engine/session, repositories (SQL)
  services/      use cases: ingest_service, jobs (background ingest), anomaly_service (cached scores),
                 live_service (predictions and signals from the active model), market_data,
                 backtest_service (signals from walk-forward predictions, runs, statistics, storage)
  api/           routers and response schemas
  manipulation/  zscores (Layer 1), rules (Layer 2), isolation_forest (Layer 3), scoring (SAS), explain, synthetic events
  prediction/    models, training, tuning, artifacts, registry, walk_forward, wf_store;
                 calibration/ (metrics, calibrate, abstention)
  decision/      engine (rules, reasons, explanations), expected_return, batch
  risk/          levels (stops, targets), measures (volatility, drawdown, shares), portfolio (limits)
  backtesting/   engine (event loop, buy-and-hold benchmark), metrics, stats (bootstrap CI, deflated Sharpe, random baseline)
  evaluation/    final (the one-time locked test evaluation: lock, models, walk-forward, detector)
frontend/src/    components (layout, ui), pages (one per workspace + registry), charts, hooks,
                 services (API client), lib (format, glossary, status), theme
config/          default.yaml: every tunable parameter
scripts/         init_db.py, ingest.py, dev.sh, check.sh
ml/              notebooks (01_eda.ipynb), training, evaluation, datasets/snapshots, artifacts
docs/            this folder
```
