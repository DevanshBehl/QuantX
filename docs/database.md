# Database

QUANTX stores everything in one **SQLite** file (default `data/quantx.db`), accessed through
SQLAlchemy 2. The schema is defined in `backend/app/database/models.py`, and `scripts/init_db.py`
creates it.

**Why SQLite.** It is a single-user, local research tool with about 30 assets × 4,000 days
(~120k bars). SQLite needs no server, ships with Python, and the whole database is one file to
copy or delete. Two settings are switched on for every connection
(`database/session.py`):

- **WAL mode** (write-ahead logging) lets the dashboard read while an ingestion is writing;
- **foreign keys**, which SQLite otherwise ignores, so a bar can never point to a missing asset.

**Constraints as a safety net.** Cleaning code validates data first. The database checks the
most important rules a second time with `CHECK` constraints, so a bug in Python cannot store an
impossible row. Examples: prices must be positive, `high ≥ low`, and prediction probabilities
must each be in [0, 1] and sum to 1.

**Indicators are not stored.** RSI, moving averages and similar values are cheap to compute and
would go stale whenever prices are re-adjusted, so they are computed on demand.

## Tables

```mermaid
erDiagram
    ASSETS ||--o{ OHLCV_BARS : has
    ASSETS ||--o{ DATA_QUALITY_REPORTS : has
    ASSETS ||--o{ PREDICTIONS : has
    ASSETS ||--o{ ANOMALY_ALERTS : has
    ASSETS ||--o{ TRADING_SIGNALS : has
    MODEL_VERSIONS ||--o{ PREDICTIONS : produces
    MODEL_VERSIONS ||--o{ MODEL_METRICS : evaluated_by
    PREDICTIONS ||--o| TRADING_SIGNALS : informs
    BACKTEST_RUNS ||--o{ SIMULATED_TRADES : contains
    BACKTEST_RUNS ||--o{ BACKTEST_EQUITY : tracks
```

### Market data (filled by Module A)

| Table | One row is | Key points |
|---|---|---|
| `assets` | One tradable symbol | `symbol` unique; `asset_type` ∈ equity, etf, crypto, index |
| `ohlcv_bars` | One trading day of one asset | Primary key `(asset_id, date)`, so a day cannot be stored twice. `quality_flags` bitmask (see [data_pipeline.md](data_pipeline.md#4-cleaning-and-validation)). `adj_mode` and `source` record how the price was produced |
| `fx_rates` | One currency's rate on one day | Units per US dollar at the end of the day. Primary key `(currency, date)`. Separate from `assets`, so rates can never enter a model or backtest |
| `data_quality_reports` | One ingestion of one asset | Rows fetched / stored / rejected, duplicates, gaps, date range, `snapshot_sha256`, and a `details` JSON with the per-rule counts and gap ranges |

### Models and outputs (filled from Week 5 on)

| Table | One row is | Key points |
|---|---|---|
| `model_versions` | One trained model | Features, config, the data snapshot hash and the split dates it was trained on: enough to reproduce it |
| `model_metrics` | One metric on one data split | "Long" format (`metric_name`, `value`), so new metrics need no schema change |
| `predictions` | Probabilities for one asset, date and horizon | `p_up + p_down + p_sideways = 1` enforced. `status` OK or ABSTAIN (the model declines when unsure) |
| `anomaly_alerts` | One suspicious-pattern alert | Score 0–100. `label_source` ∈ synthetic, documented_case, unlabeled, so test events are never confused with real ones |
| `trading_signals` | One decision for one asset and date | Decision, expected return before and after costs, stop and target levels, reasons |

### Simulation (filled from Week 9 on)

| Table | One row is |
|---|---|
| `backtest_runs` | One backtest: settings, status, summary metrics |
| `backtest_equity` | Portfolio value on one day of one run |
| `simulated_trades` | One simulated round trip: entry, exit, costs, profit, exit reason |
| `jobs` | One background task (ingest, scan, backtest, train) and its progress |

## Changing the schema

There is no migration tool yet: the database holds derived data that can always be rebuilt from
providers or snapshots. After changing `models.py`, delete `data/quantx.db` and run
`scripts/init_db.py`, then re-ingest. If the project ever stores data that cannot be rebuilt,
add Alembic migrations first.
