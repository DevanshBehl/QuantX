# Configuration

Every tunable number lives in **`config/default.yaml`**. Code never hard-codes a threshold that
someone might want to change. The file is loaded once into typed, validated Python objects
(`backend/app/core/config.py`). A typo or an impossible value stops the program at startup with
a clear error, instead of producing quietly wrong results later.

Checks performed on load include: unknown keys are rejected; `data.end` must be after
`data.start`; split dates must be in order; detector weights must sum to 1; category
thresholds must increase; and the benchmark must be part of the universe.

To use a different file, set `QUANTX_CONFIG=/path/to/file.yaml`.

## Settings by section

Sections marked *(later)* are read by modules not built yet. Their meaning is listed so the file
can be understood as a whole.

### `universe`, `benchmark`

The assets QUANTX works with, and the one used as the market reference (SPY, an S&P 500 ETF).
The mix is deliberate: liquid large caps and broad ETFs for prediction, high-volatility names
(GME, AMC, TSLA) where extreme events occur, and crypto, which trades every day and moves more.

### `indices`

Market indices shown on the Market Indices page, as Yahoo symbols starting with `^` (`^NSEI` is the
Nifty 50). They are for tracking only and are downloaded with `scripts/ingest.py --indices`. A
`^` symbol in `universe`, or any other symbol here, is rejected at startup.

### `funds`

Index funds listed outside the US, each with the index it follows. They are downloaded with
`scripts/ingest.py --funds` and have their own experimental model (decision D63). A fund may not also
be in `universe`. After changing the list, run `ml/experiments/global_funds.py` again.

### `currencies`

Three-letter codes whose exchange rates against the US dollar are downloaded with
`scripts/ingest.py --currencies`. They let a portfolio or the index comparison use one currency.

### `index_alerts`

Unusual index moves ([detector.md](detector.md#unusual-moves-in-market-indices)). `lookback` (60) is
how many past sessions a day is compared with; `unusual` (0.99) and `extreme` (0.999) are the
shares of reference days a move must exceed.

### `data`: Module A

| Key | Default | Meaning |
|---|---|---|
| `provider` | `yfinance` | Data source (`yfinance` or `csv`) |
| `start` / `end` | 2010-01-01 / `null` | History to fetch, inclusive; `null` means up to the latest finished session |
| `interval` | `1d` | Daily bars only (free intraday history is too short) |
| `auto_adjust` | `true` | Use split/dividend-adjusted prices |
| `max_gap_days` | 5 | Missing trading days before a bar gets the `AFTER_GAP` flag |

### `labels`

What the model predicts. `horizon` (5 days): look 5 trading days ahead. With
`threshold_mode: vol_scaled`, a move counts as UP or DOWN only if it exceeds
`k × recent volatility × √horizon`; otherwise it is SIDEWAYS. A calm stock moving 2% is
meaningful, while a volatile one moving 2% is noise, and this rule adapts to that.
`fixed_threshold` is the alternative: one fixed percentage for every asset. Why the
defaults were chosen: [features.md](features.md#chosen-settings-h--5-vol_scaled-k--05).

### `splits`

Data is split **by time**, never shuffled: train until `train_end`, tune until `val_end`,
calibrate until `calib_end`, and everything after is the untouched test period. `embargo_days`
leaves a gap between periods, because a 5-day label at the end of one period overlaps the
start of the next. The test period is locked in code: see [features.md](features.md#splits-plan-113).

### `models`, `abstention` *(later)*

`seed` fixes randomness for reproducibility. `xgb_trials` is the tuning budget. `calibration`
lists the methods to compare. The `abstention` values define when the model should say "not
sure" and produce no signal: top probability too low, margin over the runner-up too small,
probabilities too spread out (entropy), or too little history.

### `detector` *(later)*

The anomaly score is a weighted blend (`weights`) of three detectors. It looks at the last
`lookback` days, and the Isolation Forest is fitted on `iforest_window_years` of past data.
`categories` are the score boundaries between low / moderate / high / extreme.

### `decision`, `costs`, `risk`

`decision`: probability thresholds for BUY/SELL (`theta_buy`, `theta_sell`), the minimum gap
between P(UP) and P(DOWN) (`delta`), the minimum expected return after costs (`rho_min`), the
anomaly-score levels that block (`sas_veto`) or weaken (`sas_caution`) a signal, and the minimum
risk/reward (`min_rr`). θ, δ and ρ_min were chosen on the validation split and are frozen
([decision_engine.md](decision_engine.md#thresholds-chosen-on-validation-data-d35)). Change them
only by rerunning `ml/training/select_thresholds.py`. `costs`: commission and slippage per side,
in basis points (1 bp = 0.01%); crypto has its own slippage (`crypto_slippage_bps`). `risk`:
stop and target distances in multiples of ATR (average true range), the fraction of equity
risked per trade, and position and exposure caps.

### `backtest` *(later)*

Starting capital, whether shorting is allowed (off by default), how often the model is retrained
during a simulation, and the maximum share of an asset's average daily volume a simulated order
may take.

## Environment variables

These describe *where things are*, not how the analysis behaves, so they live outside the YAML
file. Set them in the shell or in `backend/.env` (template: `.env.example`).

| Variable | Default | Meaning |
|---|---|---|
| `QUANTX_DB_PATH` | `data/quantx.db` | SQLite database file |
| `QUANTX_CONFIG` | `config/default.yaml` | Configuration file |
| `QUANTX_SNAPSHOT_DIR` | `ml/datasets/snapshots` | Where snapshots are written |
| `QUANTX_ARTIFACT_DIR` | `ml/artifacts` | Where trained models, their metadata and `runs.csv` are written |
| `QUANTX_DIARY_DIR` | `data/diary` | The forecast diary's own databases, log and page data |
| `QUANTX_LOG_LEVEL` | `INFO` | Logging verbosity |
| `CORS_ORIGINS` | `http://localhost:5173` | Browser origins allowed to call the API |

No secrets or API keys are needed.
