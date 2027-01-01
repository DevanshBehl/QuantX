# Data pipeline (Module A)

Module A turns raw daily prices from a provider into clean, validated, stored and frozen data.
Every later module depends on it. An error here would quietly corrupt everything built on top,
so the rules are strict, written down here, and each one has a test.

```mermaid
flowchart LR
    P[Provider<br/>yfinance · CSV] --> N[Normalize<br/>columns, types, dates]
    N --> C[Clean & validate<br/>reject · flag]
    C --> S[Snapshot<br/>CSV + SHA-256 manifest]
    C --> D[(SQLite<br/>assets · ohlcv_bars ·<br/>data_quality_reports)]
```

| Code | Role |
|---|---|
| `backend/app/data/provider.py` | The provider interface, symbol checks, provider factory |
| `backend/app/data/yfinance_provider.py`, `csv_provider.py` | The two providers |
| `backend/app/data/normalize.py` | Raw provider frame → canonical shape |
| `backend/app/data/sessions.py` | Which bars are final (session cutoff) |
| `backend/app/data/cleaning.py` | Every validation and flagging rule |
| `backend/app/data/snapshot.py` | Writing and verifying hashed snapshots |
| `backend/app/database/repositories/market.py` | Storing assets, bars, quality reports |
| `backend/app/services/ingest_service.py` | Runs the steps in order for a list of symbols |
| `scripts/ingest.py` | Command line |

## 1. What the data is

One **bar** is one trading day for one asset:

| Field | Meaning |
|---|---|
| `date` | The trading session's calendar date, in the exchange's local time |
| `open`, `high`, `low`, `close` | First, highest, lowest and last traded price of the day |
| `volume` | Number of shares (or coins) traded that day |

This is "OHLCV" data. It shows *what* prices did, but not *who* traded or what orders were
placed. That limits what the anomaly detector can claim (see plan §12.1).

**Adjusted prices.** By default prices are *split- and dividend-adjusted* (`auto_adjust: true`).
After a 4-for-1 split, a raw series would show a fake 75% crash. Adjustment rescales all earlier
prices so returns stay correct. The catch: every new dividend or split rescales the *entire*
history, so the same day can have a different stored price after a re-download. The pipeline
handles this in two ways. Snapshots freeze the data, and storage replaces whole windows instead
of mixing old and new rows (section 6).

## 2. Providers

A provider is anything that implements the `MarketDataProvider` interface:

```python
class MarketDataProvider(Protocol):
    name: str
    adj_mode: str                                     # "auto_adjust", "raw", ...
    def fetch_ohlcv(symbol, start, end=None, interval="1d") -> DataFrame
    def get_asset_info(symbol) -> AssetInfo           # name, type, exchange, currency, timezone
```

Downstream code only uses this interface, so adding a data source never touches cleaning,
storage or modelling. Providers fetch and normalize; they do **not** clean. Cleaning is one
shared step, so switching sources cannot change the rules.

| Provider | Use |
|---|---|
| `YFinanceProvider` | Default. Free daily history for stocks, ETFs, indices and crypto |
| `CsvProvider` | Offline work, tests, and reading a snapshot back (same folder layout) |

**Why yfinance, and its risks.** It is free, needs no API key, and covers decades of daily data.
But it is an *unofficial* scraper of Yahoo's website, and Yahoo can change or rate-limit it at
any time. The provider defends against this:

- each request has a timeout and is retried 3 times with exponential backoff (2 s, then 4 s);
- a request that still fails raises `ProviderError` and nothing is written for that symbol;
- an empty response is an error, not an empty success;
- training never calls Yahoo at all. It reads snapshots.

Yahoo treats `end` as *exclusive*. QUANTX uses *inclusive* ends everywhere, so the provider
adds one day before calling Yahoo.

If Yahoo has no metadata for a symbol, the asset type is inferred from the ticker: `^GSPC` →
index, `BTC-USD` → crypto, otherwise equity.

## 3. Normalization

`to_canonical()` brings any provider's frame to one shape: columns
`date, open, high, low, close, volume`; dates as plain calendar days; values as floats.
Unparseable values become missing (NaN), and cleaning decides what to do with them.

**Dates and time zones.** Yahoo stamps a daily bar as midnight in the *exchange's* time zone,
e.g. `2024-01-02 00:00 America/New_York`. The pipeline keeps that local calendar date and drops
the zone. Converting to UTC first would shift Asian exchanges' bars to the previous day.

## 4. Only finished days are accepted

While a market is open, Yahoo already returns a bar for *today*. That bar is still changing:
its "close" is just the latest trade and its volume covers only part of the day. Storing it as
a finished day would put wrong values into the history.

`sessions.last_complete_session()` decides the latest bar date that counts as final:

| Asset | Final when | Why |
|---|---|---|
| Stocks, ETFs, indices | 18:00 in the **exchange's** time zone (default New York) has passed on that date | US markets close at 16:00; Yahoo may still revise the bar shortly afterwards |
| Crypto | The UTC day has ended | Crypto trades around the clock; Yahoo's daily crypto bars are UTC days |

This is judged in the exchange's time zone, never the computer's. At 01:30 on the 18th in India,
New York is still trading the 17th, so a rule based on "today's local date" would accept a
half-finished bar. Bars after the cutoff are rejected and counted as `not_final`. The next
ingestion after the close picks them up.

## 5. Cleaning and validation

`clean_bars()` applies one fixed set of rules, whatever the provider. Each row ends up in one of
three states.

### Rejected: removed and counted, never repaired

| Rule | Why |
|---|---|
| Dated after the last complete session (section 4) | Still changing, or in the future |
| Duplicate date: keep the **last** row fetched | Providers append corrections; the later row is the corrected one |
| Missing `close` | Close is the price every return is computed from |
| Missing `open`, `high` or `low` | Filling them in would invent data. The plan forbids synthesizing prices |
| Price ≤ 0 | Impossible for these assets |
| `high` below `open` or `close`, or `low` above them | Physically impossible bar: the high must be the highest price of the day |
| Volume negative or missing | Impossible / unusable |
| Close jumps ≥ 5× and is back within 25% after at most 5 bars (not crypto) | A data error around a split: the bars are at a wrong scale |

The OHLC check allows a relative tolerance of 10⁻⁶. Adjustment multiplies prices by
floating-point factors, so a genuine bar can show a close a few billionths above the high. That
is rounding noise, not bad data.

### Kept but flagged: stored with a `quality_flags` bitmask

| Flag (bit) | Condition | Why keep it |
|---|---|---|
| `ZERO_VOLUME` (1) | Volume is 0 on a day with a bar | Possibly a data glitch. Later volume statistics exclude these days rather than lose the price |
| `EXTREME_RETURN` (2) | One-day log return beyond ±0.5 (about −39% / +65%), non-crypto only | It could be an error *or* a real event like GameStop in January 2021. The anomaly detector exists to study exactly these, so cleaning must never delete them |
| `AFTER_GAP` (4) | More than `max_gap_days` (default 5) trading days missing before this bar | Indicators that span the gap would be misleading. Feature code will set them to missing |

A bitmask lets one integer hold several flags: a value of 5 means `ZERO_VOLUME` and `AFTER_GAP`
(1 + 4).

**Counting gaps.** Crypto trades every day, so its gaps are counted in calendar days. Other
assets are counted in weekdays. Exchange holidays are not modelled, so a holiday counts as one
missing day, well below the threshold of 5. Missing days are **never forward-filled**: copying
the last price forward would create days with zero return that never happened.

### Clean
Everything else. On a normal liquid stock, almost every row.

The test suite includes a property-based test (Hypothesis) that feeds hundreds of randomly
corrupted frames through cleaning and checks that the output always has unique sorted dates, no
missing values, positive prices, consistent highs and lows, and no invented dates.

## 6. Storage

Everything is fetched and cleaned first, then the snapshot is written, then each symbol is stored
in **one database transaction**:

1. create or update the `assets` row (metadata is filled in, never blanked);
2. **replace** the asset's bars inside the requested `[start, end]` window;
3. add a `data_quality_reports` row with the counts and the snapshot hash.

Why replace instead of a row-by-row upsert? After a dividend, Yahoo rescales the whole history.
Merging row by row would mix two adjustment bases in one series, and returns across the seam
would be wrong. Replacing the window also makes re-runs **idempotent** (running twice gives the
same result) and removes rows that a stricter rule now rejects. Bars *outside* the window are
left alone. Running the default ingest (config start date to today) therefore refreshes each
asset's full history.

A provider failure for one symbol is recorded and the run moves on. Nothing is written for
that symbol, and the others are unaffected.

## 7. Snapshots

Every network ingestion writes a frozen copy of the cleaned data:

```text
ml/datasets/snapshots/2026-12-18/
    SPY.csv  AAPL.csv  ...    date, open, high, low, close, volume, quality_flags
    assets.json               metadata per symbol
    manifest.json             provider, adj_mode, per-file SHA-256, combined snapshot_sha256
```

A **SHA-256 hash** is a fingerprint of a file's exact bytes. Change one digit and the hash is
completely different. `snapshot_sha256` combines the hashes of every file, so one short string
identifies the whole dataset. It is stored with every quality report, and later with every
model version and backtest. "Which data was this result computed on?" always has an exact
answer.

- `verify_snapshot(folder)` re-hashes every file and fails if anything changed.
- A snapshot folder is a valid `CsvProvider` source, so old experiments can be re-run offline.
- Prices are written with round-trip float precision: reading a snapshot back gives *exactly*
  the same numbers.
- Market indices are never written to a snapshot, because training reads the newest one. Funds listed
  outside the US have their own folder, `snapshots/funds/<date>/`, for the same reason.
- Re-ingesting on the same day updates that day's folder. A snapshot never mixes providers or
  adjustment modes (that raises `SnapshotInvalid`).
- Snapshots are git-ignored (they are data, and can be regenerated). The manifest is small enough
  to attach to a report.

### Exchange rates

Code: `app/data/fx.py`, `app/services/fx_service.py`; tests: `test_fx.py`. Rates take their own path: they
have no volume and are not assets. Only the close is used, its date is moved back one bar (Yahoo is a
day late), today's unfinished rate is skipped, and single wrong days are dropped (D67).

## 8. Running it

```bash
backend/.venv/bin/python scripts/ingest.py                                   # full universe
backend/.venv/bin/python scripts/ingest.py --indices                         # market indices, no snapshot
backend/.venv/bin/python scripts/ingest.py --funds                           # index funds outside the US
backend/.venv/bin/python scripts/ingest.py --currencies                      # exchange rates
backend/.venv/bin/python scripts/ingest.py --symbols SPY AAPL --start 2020-01-01
backend/.venv/bin/python scripts/ingest.py --provider csv --csv-dir <folder>  # offline
```

Output: one line per symbol with rows stored, rejected, duplicates, gaps, zero-volume days
(`0vol`), extreme returns (`xret`) and the date range, then the snapshot folder and hash. Exit
code 0 means every symbol succeeded, 2 means some failed (listed with the reason), and 1 means a
fatal error. CSV ingestion skips the snapshot by default (the data is already on disk);
`--snapshot` / `--no-snapshot` override this.

## 9. The current dataset

The default universe (26 assets, `config/default.yaml`) ingests with no failures: about 108,000
daily bars. Stocks and ETFs go back to January 2010. Later listings (TSLA mid-2010, AMC 2013)
and crypto (BTC from 2014, ETH and DOGE from late 2017) start when Yahoo's history starts.
So 24 of the 26 assets have 10+ years of history; ETH and DOGE have about 9 (the plan's
"≥ 25 assets × 10+ years" is met for 24, limited by the data source, not the pipeline).

No bar has been rejected for bad values; the only rejections are unfinished sessions (section 4).
All 15 rows flagged as extreme returns are in GME and AMC. They cluster in the meme-stock rallies
of January–February 2021 and May–June 2024. These are genuine, heavily reported market events
that look like the pump-and-dump patterns the anomaly detector searches for, which makes them the
key test of whether it over-calls "suspicious" activity.

The quality report for every asset is in `data_quality_reports`. For a quick look:

```bash
sqlite3 data/quantx.db "SELECT a.symbol, r.rows_stored, r.rejected, r.gaps, r.details
                        FROM data_quality_reports r JOIN assets a ON a.id = r.asset_id
                        ORDER BY r.run_at DESC LIMIT 26;"
```

## 10. Known limitations

| Limitation | Effect | Handling |
|---|---|---|
| **Survivorship bias.** The universe is today's well-known names | Companies that failed or were delisted since 2010 are missing, so backtests look better than reality | Stated in every backtest report. A point-in-time universe is future work |
| **Adjusted history changes** | Re-downloads can change past prices | Snapshots freeze data; models record the snapshot hash |
| **Crypto trades 7 days a week, stocks 5** | Cross-asset features (e.g. SPY context on a Saturday) need an alignment rule | Decided in feature engineering (Weeks 3–4) |
| **No exchange holiday calendar** | Holidays count as 1 missing weekday; an early-close day is treated like a normal one | Far below the gap threshold; the 18:00 cutoff is after any early close |
| **Yahoo is unofficial** | Can break or rate-limit | Retries, `ProviderError`, CSV fallback, snapshots |
