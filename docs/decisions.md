# Design decisions

Each entry records a choice, the alternatives, and the reason. Newest last. When a decision
changes, add a new entry that replaces the old one rather than editing history.

---

### D1. Daily bars, not intraday

**Choice:** one bar per trading day.
**Alternatives:** minute or hourly bars.
**Why:** free intraday history from Yahoo covers only recent weeks. Daily data gives 10+ years
per asset: enough to train, validate and backtest across several market regimes (2015–16,
2020 crash, 2022 bear market). It also matches the plan's honesty rule: QUANTX never claims to
be real-time.

### D2. Yahoo Finance (yfinance) as the primary source, with snapshots

**Choice:** yfinance for downloads; every download frozen into a hashed snapshot.
**Alternatives:** Alpha Vantage (official but strict free-tier limits), Stooq (format may
change), paid APIs (excluded by the no-cost requirement).
**Why:** free, no key, and wide coverage. Its weakness (unofficial, can break) is contained:
training and backtests read only snapshots, so a Yahoo outage cannot change or block a result.

### D3. SQLite, no server database

**Choice:** one SQLite file with WAL mode and foreign keys on.
**Alternatives:** PostgreSQL.
**Why:** a single-user local tool with ~100k rows. SQLite needs no installation or running
service, and the database is one file. Excluded from scope: Docker, Redis, PostgreSQL.

### D4. Cleaning rejects or flags, never repairs

**Choice:** impossible rows are dropped and counted; unusual rows are kept with a flag; missing
values are never filled in.
**Alternatives:** interpolate missing prices, clip outliers, forward-fill gaps.
**Why:** every repair invents data. Clipping extreme moves would delete the very events the
anomaly detector studies (GME 2021). Forward-filling creates zero-return days that never
happened, which distorts volatility and the model's labels.

### D5. Replace the stored window on re-ingest, instead of merging rows

**Choice:** delete the asset's bars in `[start, end]`, then insert the new ones, in one
transaction.
**Alternatives:** row-by-row upsert.
**Why:** adjusted prices rescale the whole history after each dividend or split. Merging would
mix two scales in one series and create false returns at the join. Replacement is also
idempotent.

### D6. Only finished sessions are stored, judged in exchange time

**Choice:** a bar is accepted only after 18:00 exchange time on its date (crypto: after its UTC
day ends).
**Alternatives:** accept whatever the provider returns; or cut off by the computer's local date.
**Why:** found during the first real ingestion. It ran while New York was trading, and Yahoo's
in-progress bar for that day passed validation for 25 of 26 assets. A local-date rule fails for
users east of New York: in India it is already "tomorrow" while the US session is still open.
The 2-hour buffer after the 16:00 close allows for Yahoo's late revisions.

### D7. Snapshots as CSV, not Parquet

**Choice:** one CSV per symbol.
**Alternatives:** Parquet (smaller, faster).
**Why:** CSV needs no extra dependency (Parquet needs `pyarrow`), can be opened in any tool, and
writes byte-for-byte the same output for the same data, so the hashes are stable. At ~4,000 rows
per asset, speed and size do not matter.

### D8. Exception names follow the plan, not the linter

**Choice:** `AssetNotFound`, `InsufficientData`, … (ruff rule N818 disabled).
**Why:** the plan's API section uses these names. Matching the specification beats a naming
convention.

### D9. Tailwind CSS v4 with tokens in CSS

**Choice:** design tokens in an `@theme` block in `src/index.css`, mirrored in `src/theme/tokens.ts`.
**Alternatives:** `tailwind.config.ts` (the plan's wording, from Tailwind v3).
**Why:** Tailwind v4 is configured in CSS; the JS config is legacy. Chart libraries cannot read
CSS variables, hence the TypeScript copy.

### D10. TypeScript pinned to 5.9

**Why:** TypeScript 6 and 7 were available, but `typescript-eslint` supports below 6.1 and
`openapi-typescript` requires 5.x. Revisit when both support a newer major version.

### D11. A `details` column on data quality reports

**Choice:** a JSON column beside the plan's fixed counters.
**Why:** the plan's columns record totals (rejected, gaps). The per-rule breakdown (which rule
rejected how many rows, the exact gap date ranges) is what someone checking data quality
actually needs. JSON avoids a column per rule.

### D12. EMA and RSI seeded with an n-period average (original definitions)

**Choice:** recursive averages start from the simple average of the first *n* values.
**Alternatives:** start from the first value, as `ta` and pandas' default EWM do.
**Why:** it is how Appel (EMA/MACD) and Wilder (RSI, ATR) defined them, and the plan asks for the
original formulas. The two versions converge geometrically (below 10⁻⁹ after a few hundred days),
so tests check exact agreement with a textbook loop and 10⁻⁶ agreement with `ta` after a burn-in.

### D13. Research reads snapshots, never the live database

**Choice:** notebooks and (later) training load data through `app.data.loader.load_snapshot`,
which verifies every file's hash first.
**Why:** a chart or metric must be reproducible from the exact data it came from. The database
changes with every ingestion; a snapshot does not.

### D14. Notebook dependencies are an optional extra

**Choice:** `pip install -e '.[research]'` adds JupyterLab and matplotlib; the core install does not.
**Why:** the API server and tests do not need them, and they are the heaviest dependencies.

### Open: market context for crypto on non-trading days

The EDA found 31% of crypto bars fall on days without a SPY bar. Recommended: an as-of join
(use the latest SPY values known on that date). To be decided with the feature pipeline in Week 4.
