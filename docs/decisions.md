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

*The mirrored TypeScript copy was removed in D69.*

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

### D15. Market context for crypto on non-trading days: as-of join

**Choice:** on days without a SPY bar (31% of crypto rows: weekends and US holidays), crypto rows
take the latest SPY values already known, e.g. Friday's on a Saturday.
**Alternatives:** drop those crypto rows; leave the SPY features missing on those days; fill
them with zero.
**Why:** it keeps every crypto row and never uses future data. SPY's close is final at 16:00
New York, before the crypto day ends at midnight UTC. Dropping rows would remove a third of the
crypto data, and zero would claim a flat market that was never observed.

### D16. The label horizon counts bars, not calendar days

**Choice:** h = 5 means 5 bars: a trading week for stocks, 5 calendar days for crypto.
**Alternatives:** a calendar horizon (7 days for everyone).
**Why:** every feature is also defined in bars (a 20-day average is 20 bars), so features and
labels stay consistent within each asset. A calendar horizon would give crypto 7 bars and stocks
5, with an uneven number of bars across holidays. The difference is documented in
[features.md](features.md).

### D17. Labels: h = 5, volatility-scaled threshold, k = 0.5

**Choice:** the defaults in `config/default.yaml`.
**Alternatives:** h = 1 or 10; k = 0.25, 0.75 or 1; a fixed threshold.
**Why:** k = 0.5 keeps every class above a quarter of the training rows (26 / 40 / 35%). A
fixed 1% threshold gives SIDEWAYS shares from 12% (AMC) to 45% (DIA), so the label would mostly
encode volatility. The full comparison is in [features.md](features.md#chosen-settings-h--5-vol_scaled-k--05).

### D18. No day-of-week feature (for now)

**Choice:** the optional `dow` feature from plan §10.2 is not built.
**Why:** the plan marks it optional, its meaning differs between crypto (7-day week) and stocks
(5-day week), and there is no evidence yet that it helps. It can be added in Week 6 if feature
importance or validation results suggest it.

### D19. Volume change uses ε only next to a zero volume

**Choice:** `vol_chg_1 = ln(Vₜ / Vₜ₋₁)` exactly when both volumes are positive. Only when one of
them is 0 does it become ln((Vₜ + 1) / (Vₜ₋₁ + 1)).
**Alternatives:** always add ε = 1 share, as a literal reading of "with ε" in the plan suggests.
**Why:** always adding ε makes the feature depend slightly on the size of the volume, which
breaks the scale-free rule that the pooled model relies on. With this rule the feature is exactly
scale-free on real data, which has no zero-volume days.

### D20. Detector range signal scored in logs

**Choice:** `z_range` is the robust z-score of ln((H − L)/C), not of (H − L)/C as in plan §12.2.
**Why:** the raw range cannot be negative and has a long upper tail, so a symmetric median/MAD
baseline flags it far too often: 5.6% of days at z ≥ 3, against 1.3% for the log range. Volume
is already scored in logs for the same reason. Days with high = low have no log range and are
left out.

### D21. S_z from the empirical distribution of z*, not a normal curve

**Choice:** Layer 1's score S_z is the percentile of z* among all assets' training-period days
(`ZReference`). The plan's 2·Φ(z*) − 1 remains available for comparison.
**Alternatives:** the plan's normal mapping; the normal mapping with a stricter threshold.
**Why:** z-scores on real data have fat tails, so the normal mapping gives S_z ≥ 0.95 on about a
quarter of all days and cannot separate unusual days from ordinary ones. The EDA already
concluded that thresholds should come from observed quantiles (data_analysis.md §2). Layer 3
converts the Isolation Forest score to a percentile in the same way. The detector weights
(0.35 / 0.35 / 0.30) were set with the normal mapping in mind, so the Week 6–7 synthetic study
must check them with this one.

### D22. XGBoost early stopping on the end of the training period, not on validation

**Choice:** the number of trees is chosen on the last 20% of the training period (purged and
embargoed), and the model is then refitted on the whole training split.
**Alternatives:** early stopping on the validation split, as plan §11.1 literally says.
**Why:** if validation decides when to stop, the validation score is no longer an
out-of-sample measurement, and the comparison with logistic regression (which uses nothing
from validation) would favour XGBoost. Week 6's walk-forward tuning uses the same principle
inside each fold.

### D23. XGBoost runs single-threaded

**Choice:** `n_jobs=1`.
**Why:** multi-threaded tree building can change results in the last bits of floating point
between runs. Single-threaded, a saved model reproduces its predictions exactly, which the
training script checks after every save. Training takes about a second on this dataset, so
speed is not a concern.

### D24. Seeded random search instead of Optuna

**Choice:** hyperparameters are tuned with a seeded random search over the plan's ranges
(`app.prediction.tuning`). Trial 0 is the untuned default.
**Alternatives:** Optuna's TPE sampler (the plan's first option).
**Why:** the plan allows this when dependencies must stay minimal, and Optuna was not
installed. With 50 trials over 7 parameters, random search is a standard, well-understood
baseline. On this data the top 10 settings score within about 0.001 log loss of each other, so a
smarter sampler would change little. Every trial is logged, which the deflated Sharpe ratio
needs later.

### D25. Logistic regression's C searched down to 10⁻⁵

**Choice:** 13 values from 10⁻⁵ to 10, half a decade apart.
**Alternatives:** the plan's range, 10⁻³ to 10.
**Why:** with the plan's range the best C was the lowest value tried, so the real optimum lay
outside it. Extending the grid shows a clear minimum around C = 3·10⁻⁴ (strong regularization),
with worse scores on both sides.

### D26. Tuned models are refitted on train + val; CV is their comparison

**Choice:** after tuning, the chosen logistic regression and XGBoost (and climatology) are
refitted on all of 2010–2020. They are compared by their mean walk-forward CV metrics, not by a
validation-split score.
**Alternatives:** refit on train only and keep the validation split as a final check.
**Why:** tuning already used the validation period (it is inside the CV folds), so a later
"validation score" would no longer be out of sample. Refitting on all of it gives the model the
most recent data before the calibration period. Honest held-out checks still exist: the
calibration split (Week 7) and the locked test split.

### D27. How R4 and the pump-and-dump label are pinned down

**Choice:** the run-up's *base* is the lowest close of the 5 days before its R1 day, and its
*peak* the highest close since then. The volume spike may fall on the R1 day or the 4 days
before it.
**Why:** plan §12.2 defines the rules in words. Measuring against the lowest recent close uses
the whole run-up (a 5-day pump fires R1 several times), and a pump's heaviest trading often
comes on its first days rather than at its top.

### D28. Isolation Forest windows shorter than 3 years at the start of the data

**Choice:** a year is scored whenever the window before it has at least 1,000 complete rows,
even if it covers less than 3 years. In practice: 2011 (trained on 2010) and 2012 (2010–2011).
2010 is not scored.
**Why:** the alternative, leaving 2011–2012 unscored, would remove two years from the detector
evaluation. The forest still uses only past data, and later years use the full 3-year window.

### D29. A tail mapping before the layers are combined

**Choice:** S_z and S_if are passed through T(p) = clip(−log10(1 − p) / 3, 0, 1) before
being weighted into the Suspicious Activity Score. A day in the top 10% gets 0.33, the top 1%
0.67, the top 0.1% 1.
**Alternatives:** the plan's literal sum of percentiles.
**Why:** a percentile is 0.5 on a perfectly ordinary day, so the literal sum gave every day
about 30 points: 30% of real days were MODERATE and the plan's ≤ 1 alert per asset-year
was out of reach (12 MODERATE episodes per asset-year). With the mapping, 97.6% of real days
are LOW and HIGH+ alerts fall to 0.47 per asset-year, with 94% recall of injected events
(ml/evaluation/detector_eval.md).

### D30. Missing Isolation Forest score: the other weights are rescaled

**Choice:** when S_if is missing (2010, before any forest exists), w_z and w_r are rescaled to
sum to 1. Without S_z (first 60 bars of an asset) there is no score.
**Why:** leaving the term out would cap those days at 70 points; treating it as 0 would bias
them downwards. Rescaling keeps the 0–100 scale comparable.

### D31. Alerts are counted as episodes

**Choice:** for the false-alert rate, days at or above a threshold are merged into one episode
when they are at most 5 bars apart.
**Why:** one event raises the score on several consecutive days. Counting days would make the
rate depend on event length, not on how often a user is actually alerted.

### D32. Calibrated models are new versions; reliability is provisional until Week 13

**Choice:** each calibrated model is saved as its own artifact (`<base>-<method>`, e.g.
`logreg-20261222-9807d7a-sigmoid`) with `base_version` in its metadata, and registered with
its calibration-holdout metrics (split `calib`). Its `is_reliable` flag comes from the
reliability rule (ECE ≤ 0.05, log loss below climatology, reliability curves inside bootstrap
bands) measured on the last 25% of the calibration split, purged and embargoed. Week 13
re-checks it on the test split.
**Alternatives:** overwrite the base artifact; set reliability only from test.
**Why:** versions are immutable (plan §11.5), and the decision engine (Week 8) needs a
reliability flag before the test split may be opened. The calibrators are fitted on the first
75% only, so the flag is still measured out of sample.

### D33. The calibration method is chosen by held-out log loss

**Choice:** sigmoid, isotonic and no calibration are compared on the held-out quarter of the
calibration split; the lowest log loss wins, and ECE breaks near-ties (within 1e-4).
**Why:** log loss is the primary metric (D20) and rewards both sharpness and calibration.
Isotonic regression has ~2,500 rows per class to fit on here and overfits (it was worst for
both models).

### D34. Expected return from class returns in volatility units

**Choice:** μ_up, μ_down, μ_side are pooled over all assets, measured in units of σ20·√h (the
labels' own volatility scale), and turned back into a return with the current σ_t·√h.
**Alternatives:** μ per asset or per volatility bucket, in raw returns.
**Why:** plan §14.2 allows either. A raw pooled μ would give a utility stock DOGE's expected
moves. Per-asset μ would rest on a few hundred rows each. In volatility units the classes are
stable across assets and periods (UP ≈ +1.25, DOWN ≈ −1.3 on both train and calib).

### D35. How thresholds are chosen on the validation split

**Choice:** the active model's recipe is refitted on the training split only. Its calibrator is
fitted on 2019 (first half of val), and the 27 grid points are compared on 2020 (second half,
purged and embargoed). The rule is the highest mean net 5-day return per BUY among points with
≥ 50 BUYs. μ comes from the training split. The reliability gate is off during this
measurement; the manipulation veto and abstention stay on. Plan defaults are kept if no point
qualifies.
**Alternatives:** use the final (train + val) model on validation; choose on the calibration
split; maximize Sharpe.
**Why:** the final model has seen the validation years (D26), so its validation signals would
be in-sample. The calibration split already decides the calibration method and reliability.
With the gate on, every signal is NO TRADE and nothing can be compared. A Sharpe on ~200
overlapping trades from one year is no more stable than the mean, and it is harder to explain.

### D36. The anomaly endpoints compute scores on demand and cache them

**Choice:** the API fits the detector on the stored bars at the first anomaly request (~12 s on
the full universe) and caches the scored table in the process, until the stored bars change.
Alerts are one per episode, at its peak day.
**Alternatives:** a batch job that writes `anomaly_alerts`.
**Why:** single user, single process, and the score depends on every asset (the pooled
reference and forests). Recomputing on change keeps the API and the stored data consistent
without a scheduler. The `anomaly_alerts` table stays for alerts that must be kept (e.g.
snapshots of a scan), later.

### D37. Crypto slippage is a separate setting

**Choice:** `costs.crypto_slippage_bps` (10) next to `slippage_bps` (5).
**Why:** plan §14.2 gives crypto a higher slippage, and the config had a single value.

### D38. The backtester is long-only for now

**Choice:** BUY opens a long and SELL closes it. Shorting is not simulated yet.
**Why:** shorts are off by default in the plan (§16.2), the validation thresholds found SELL
signals rare and unprofitable as shorts (D35), and a short adds borrow and margin rules that the
plan itself leaves unmodelled. It can be added symmetrically later.

### D39. The time exit fills at the open after h bars

**Choice:** a position entered at the open of bar e is closed at the open of bar e + 5.
**Why:** that holds it for 5 bars, the prediction horizon, and every exit still goes through
the next-open rule. Closing at the close of bar e + 4 would need an order decided before that
close is known.

### D40. Entry size from the signal day, levels from the fill

**Choice:** the number of shares is fixed after close t, from equity and ATR(14) at t and the
close as the entry reference. The stop and target are then set around the actual fill (next
open ± slippage) with the same ATR.
**Why:** nothing about bar t+1 is known when the order is sized. Setting the levels from the
fill keeps the risk/reward at 1.5 even when the price gaps at the open.

### D41. Annualizing a backtest by its own calendar

**Choice:** Sharpe and Sortino use √(observations per year of the equity curve). CAGR uses
calendar days.
**Why:** a run with crypto has an equity point every calendar day, a stock-only run about 252
a year. A fixed √252 would overstate a crypto run's Sharpe by √(365/252) ≈ 1.2.

### D42. Portfolio drawdown replays the current holdings

**Choice:** `/risk/portfolio` reports the drawdown of today's positions (and cash) held
unchanged over the last 252 days.
**Why:** the API receives positions, not an account history. The figure answers "how deep could
this book have fallen recently". It is hypothetical, and docs/backtesting.md says so.

### D43. Predictions for any past date carry an in-sample flag

**Choice:** `/predictions/{symbol}?as_of=` serves any date with complete features, and
`in_sample` is true for dates up to the end of the calibration split.
**Why:** the active model was fitted on train + val and calibrated on the calibration split. Its
probabilities for those dates are in-sample and must not be read as forecasts. Honest
historical forecasts are the walk-forward predictions (Week 10).

### D44. Walk-forward predicts the test period, but its results stay locked

**Choice:** walk-forward folds run from 2016 (D52) to today, including the test period, and the
files hold all their predictions. Reports show only folds calibrated before the test period,
and the backtest report covers 2016-01-01 → 2022-06-30 unless run with `--final`.
**Why:** the final evaluation (Week 13) needs out-of-sample forecasts for the test period, made
the same way. Looking at their results now would turn the test period into a second
validation set.

### D45. Each fold has its own reliability verdict; a research variant ignores it

**Choice:** a fold's forecasts may trade only if that fold's calibration passed the
reliability rule. Backtests can set `reliability_gate=false`, which removes only the
MODEL_UNRELIABLE reason; the report shows both variants, labelled.
**Why:** the gate is part of the system and must be tested as such. With every fold
unreliable, the gated run is flat, so the variant is the only way to see whether the signals
carried any information.

### D46. Walk-forward runs are files, not registered models

**Choice:** a run is a folder with the predictions (gzip CSV, ignored by git) and a
metadata.json with the recipe, folds and versions; the newest folder is used.
**Why:** a run holds 8+ refitted models that are never served live; registering them would
crowd the registry and could make one active by mistake. The predictions are reproducible from
the recipe and the snapshot.

### D47. The deflated Sharpe counts 28 configurations

**Choice:** the number of trials in the deflated Sharpe ratio is 28: the model and calibration
configurations compared in Weeks 5–7 and the threshold grid points kept in Week 8.
**Why:** the DSR corrects for picking the best of many tries; undercounting makes a lucky
result look real. 28 is a floor, which makes the test lenient rather than strict.

### D48. Exit reasons match the database; end-of-run closes have none

**Choice:** the engine names exits `sl`, `tp`, `time` and `signal`. A position still open on the
last day is closed at that close (with costs) and stored with no exit reason.
**Why:** the database restricts exit_reason to the plan's four values. A forced close at the end
of a run is not a trading exit, so it is recorded as an absence.

### D49. design.md drives the UI; the workspace lives under /app

*The colours and fonts were replaced in D69.*

**Choice:** the dashboard follows design.md: its tokens, its workspace names (Asset Research,
Market Surveillance, Predictive Research, Decision Intelligence, Risk & Exposure) and its routes
under `/app`. `/` redirects to `/app` until the landing page is built in Week 12. One colour
was added to the palette: `high` (orange), so the four anomaly categories stay distinct.
**Why:** one written design spec keeps the 8 workspaces consistent. design.md's palette has
only one warning colour, which cannot separate MODERATE from HIGH without relying on text alone.

### D50. Model evaluation is read from the artifact, not recomputed

**Choice:** `/models/{version}/evaluation` returns the holdout metrics, reliability curves,
verdict, abstention shares and coverage curve stored in the model's metadata.json when it was
calibrated. Versions without calibration return empty sections.
**Why:** the page must show exactly the numbers the reliability verdict was based on.
Recomputing would need the dataset and could drift from what was decided. Test-set metrics are
added in the final evaluation.

### D51. Alerts carry each detector layer's score

**Choice:** every alert includes the three layer scores (after the tail mapping, before
weighting), and anomaly responses include the layer weights and category cut-offs.
**Why:** design.md asks for layer contributions as evidence. With the weights, a reader (and a
test) can rebuild the SAS from its parts.

### D52. The walk-forward starts in 2016

**Choice:** the first walk-forward fold predicts 2016, fitting on 2010–2014 and calibrating on
2015. The development-period backtest therefore covers 2016-01-01 → 2022-06-30.
**Why:** the plan's acceptance criterion for backtesting is a run on at least five years out of
sample. Starting in 2019 gave only 3.5 years before the locked test period. Five years of
training data is still enough for the first fold, and the later folds are unchanged.

### D53. Pinned versions live in a lock file

**Choice:** `backend/pyproject.toml` keeps version ranges; `backend/requirements.lock` pins the
exact versions every result was produced with.
**Why:** the plan requires pinned dependency versions for reproducibility. Ranges keep the
package installable on other machines; the lock file reproduces the exact environment.

### D54. Volatility and drawdown history come from the indicators endpoint

**Choice:** `/analysis/{symbol}/indicators` gains two opt-in groups, `hv` (20- and 60-day
annualized volatility) and `drawdown` (fall from the running highest close), computed with the
risk module's own definitions. The default output is unchanged.
**Why:** the Risk page needs these as time series, and recomputing them in the browser would
create a second definition that could drift. A test checks the last value equals
`historical_vol` exactly.

### D55. A backtest records what produced its signals

**Choice:** each stored run's metrics include the model version the walk-forward recipe came
from, the data snapshot hash and the recipe, next to the walk-forward run name.
**Why:** design.md asks every backtest to show its model version and data snapshot, and the
plan's reproducibility requirement stores the snapshot hash with each backtest.

### D56. The test split is unlocked once, after a pre-registration

**Choice:** the final evaluation writes what it will evaluate (models, thresholds, costs, risk,
walk-forward run, snapshot hash, commit) and a lock file before it reads a test row. A second run
is refused unless acknowledged, and every run is recorded in the lock.
**Why:** the test split is only an honest estimate if nothing was chosen after looking at it.
Writing the choices down first makes that checkable; the lock makes a repeat visible.

### D57. End-to-end checks run against a copy of the database

**Choice:** `scripts/e2e.sh` snapshots `data/quantx.db` into a temporary folder, starts the API on
that copy and serves the production build, then drives a real headless Chrome through every
workspace. Browser tests use the DevTools Protocol directly (Node's built-in WebSocket) instead of
adding Playwright.
**Why:** the backtest flow writes runs, which must not appear in the real database. No new
dependency is needed, and the same check runs wherever Chrome is installed. It caught a real bug
the unit tests could not: number inputs whose `step` made their own default value invalid, so the
browser silently blocked the backtest form.

### D58. A coverage gate in the checks

**Choice:** `scripts/check.sh` fails below 80% coverage on the core modules (the plan's
requirement) or 90% on the whole package.
**Why:** a requirement that is not enforced drifts.

### D59. A later-listed asset's share waits in cash in the buy-and-hold benchmark

**Choice:** in the equal-weight benchmark, an asset with no price yet at the start keeps its share
of the capital as cash until its first open, when it is bought. Before, the benchmark curve began
only on the first day every asset had a price.
**Why:** with ETH and DOGE (first bars November 2017) in the universe, the old benchmark covered
November 2017 onwards while the strategy covered January 2016 onwards, so the two were measured
over different periods (development figure: +249% → corrected +632%). The bug was found while
reading the final evaluation. It changes no model, threshold or strategy result. The test-period
benchmark is identical under both versions (+93.5%), because every asset trades throughout the
test period. The test split was not re-evaluated. The one affected figure in the generated
`final_evaluation.md` (the 2016–2018 benchmark in its by-period table: −15.9%, correctly +76.3%)
is left as generated and corrected in the final report, §6.3.


### D60. One UI system: plain names, a legend on every chart, and restrained motion

**Choice:** after the final evaluation, the dashboard was reworked for consistency:
- **Shared building blocks.** `Page`, `Card`, `Table`, `Segmented`, `Toggle`, `Button`, `Field`
  and `InfoTip` replace per-page markup: one set of paddings (cards p-5, tables pl-5/px-3), one
  header style and one gap scale (gap-5).
- **Plain names.** `lib/glossary.ts` supplies plain names for every code a user can see: reasons,
  rules, patterns, features, exit reasons and thresholds. Symbols such as θ, P(UP), "bps / side"
  and "R" are written out in words. Reason codes remain only as hover titles.
- **Chart legends.** Every chart with more than one series has a legend (`charts/Legend.tsx`) and
  axis titles. Each series has a fixed colour (`theme/tokens.ts` → `series`).
- **Motion.** Entry, stagger, grow, slide-in and shimmer animations, plus scroll reveals and
  count-ups on the landing page. Each is CSS-only or a small hook (`lib/motion.ts`), and all of
  them switch off under `prefers-reduced-motion`.
- **Landing page.** The page at `/` gained the project's motivation, key facts, its eight modules,
  the final findings and the tech stack.

**Why:** the user review found inconsistent spacing and colour, unexplained abbreviations and
unlabelled multi-line charts. design.md §10 asks for every number to be understandable without
the documentation. No data, model or result changed. The landing page's findings repeat figures
already reported in the final report (§6).

### D61. Market indices are tracked, but kept out of every model and result

**Choice:** indices (`indices` in the config) are stored in the same tables with type `index`, shown
on their own page, and left out of the dataset, the detector, the overview counts and snapshots.
The prediction, signal, anomaly, risk and backtest endpoints refuse them.
**Why:** an index cannot be bought. Adding indices to the pool would also change the detector's fit
and the decision engine's class returns for the 26 existing assets, and so the evaluated results.
Two traps would appear if non-US assets were modelled later. India closes about 11 hours before
New York, so joining SPY by the same date (`attach_market_context`) would leak the future. And
Yahoo reports zero volume for the Nifty 50 on about 19% of days since 2010.
**Checked:** signals and anomaly scores for the 26 assets were identical before and after loading the
indices.

### D62. Index alerts use their own price-only measure, not the Suspicious Activity Score

**Choice:** unusual index moves come from Layer 1's z-scores without volume, with cut-offs at the 99th
and 99.9th percentile of an index-only reference. They are called UNUSUAL and EXTREME, not LOW to
CRITICAL, and have their own endpoint (`/indices/alerts`).
**Why:** five of the six pattern rules depend on volume or on a 15% five-day rise, so an index would score
near zero on 35% of the weight and the 40 / 65 / 85 categories would mean something else. A
"suspicion" score is also the wrong idea for a whole market. The evaluated detector is unchanged.

### D63. Index funds outside the US get a separate, experimental model

**Choice:** seven funds (`funds` in the config, e.g. NIFTYBEES.NS) have their own snapshot folder, model
artifact and report ([global_funds.md](../ml/evaluation/global_funds.md)). They never enter the main
pool: main models, detector, signals and backtests refuse or ignore any asset listed outside the US.
**Why:** adding them to the pool would change every reported result. Their markets also close before New
York, so a row may only use the last *earlier* SPY session; the main pipeline's same-date join would
read the future.
**Result:** in cross-validation (to 2020) the chosen model beat the funds' base rates by 0.8% log loss,
with a 95% interval above zero. On the 2022 calibration holdout it was 0.5% worse than base rates and
badly calibrated (ECE 0.086), so it is marked not reliable and its estimates never become decisions. The
locked test split was not read.

### D64. Bars at a wrong price scale are rejected

**Choice:** a close that jumps at least 5× and returns to within 25% of the old price in at most 5 bars
is dropped and counted (`scale_glitch`), except for crypto.
**Why:** Yahoo quotes NIFTYBEES.NS at a tenth of its price on 19 and 20 December 2019. Kept, those two
bars are a −90% and a +897% day. The rule changes none of the 26 main assets' bars.

### D65. No exchange rates: one currency per portfolio

*The refusal was replaced by conversion in D67. The rest still applies.*

**Choice:** risk amounts are shown in the asset's own currency, prices in pence are stored in pounds, and
a simulated portfolio that mixes currencies is refused.
**Why:** adding rupees to dollars gives a wrong total, and QUANTX stores no exchange rates.

### D66. Fund strategies have their own small simulator and trade at closing prices

**Choice:** buy and hold is compared with two fixed rules (price above its 200-day average; 50-day
average above the 200-day) by `app/backtesting/fund_strategies.py`, not by the main engine. A rule
decides on one day's close and trades at the next day's close. Results start in 2014.
**Why:** the main engine's stops, 5-day exits and 20% cap belong to the prediction system and would make
"buy and keep" impossible. Yahoo's *opening* prices for the Indian funds are often wrong (NIFTYBEES.NS
opens 10-15% away from both closes on many days in 2020), while the closes follow the index. For much of
2012 and 2013 Yahoo has no volume for these funds. The experimental fund model is not used, because it
is unreliable. The rules were fixed before any result was seen.
**Result:** no rule beat buy and hold on any fund ([report](../ml/evaluation/fund_backtests.md)).
**Known data error:** Yahoo's adjusted prices for ISF.L leave out nearly all its dividends. The fund is
labelled rather than corrected, so the data behind the fund experiment (D63) stays as it was.

### D67. Exchange rates are stored separately, with their dates corrected

**Choice:** daily rates for the config's `currencies` are stored in their own table (`fx_rates`), as units per
US dollar. Mixed portfolios and the index comparison convert with the latest rate known on each day,
at most 7 days old. Without a rate the request is refused.
**Date fix:** Yahoo dates its rates one day late, so each is stored under the previous bar's date. For
2015 onwards, daily changes then agree with US-listed currency funds on the same date (correlation 0.94
for the euro, 0.94 for the pound, 0.92 for the yen). Without the fix it is about 0.1, and every conversion
would be a day off.
**Wrong rates:** a rate more than 4% away from the median of the five days around it is dropped. Two are:
USD/INR on two days in January 2012.
**Limits:** profit and loss on a holding covers the price change only, because the purchase day and its
rate are not known. Asian and European markets close before the end-of-day rate is set, so a single
day's converted move can be slightly off; over weeks it evens out.
**Unchanged:** models, detector, signals and backtests do not use exchange rates.

### D68. Volatility forecast: the formula is used only where it passed

**Choice:** one formula for all 33 assets and funds forecasts how much prices move over the next 5 and
20 sessions, from each asset's own past volatility and daily ranges. It had to beat four simple guesses
in walk-forward folds to 2020 and again on 2021 to mid 2022, with a bootstrap interval above zero.
**Result:** it beat them in the folds for every group, but on later data it passed only for US stocks and
ETFs over 5 sessions (8% less error). It failed for crypto, for global funds and for 20 sessions. Two
causes are visible: the GME, AMC and DOGE surges of January 2021, and a training period ending in the
COVID year, after which forecasts were mostly too high. It was not changed after seeing this.
**Where it failed** the app shows an exponentially weighted average of recent squared moves (EWMA), the
simple guess with the best fold score, and labels it SIMPLE. This fallback was added after the verdict.
**Price ranges:** the 80% ranges shown held 78% to 82% of outcomes on the later data.
**Limits:** the later period is 18 months. The locked test split was not read. Signals, position sizes and
backtests do not use the forecast.

### D69. A light institutional look replaces the dark emerald one

*Replaced by D70.*

**Choice:** white panels on cool grey with a navy frame, one cobalt accent and IBM Plex Sans; a dark theme
is one click away and remembered. Labels such as HISTORICAL became quiet marks with different shapes.
Glow, gradients, hover lifts and staggered animations were removed.
**Why:** emerald was the brand, the buttons, "model estimate" and rising prices at once, so it carried no
meaning. Now green and red only mean up and down, or good and bad. A light page also projects and prints better.
**How:** every colour is a CSS variable defined once in `src/index.css`. SVG charts use the variables
directly; the price chart is a canvas, so it reads their values and redraws when the theme changes. This
replaces the colours and fonts of D49 and the mirrored token file.

### D70. Jet black and white, with colour only in the graphs

**Choice:** one black theme. The interface uses only shades of white; the `graph-*` colours appear only in
charts and data bars. The theme switch of D69 is gone. Asset lists in the top bar became a search (⌘K) over
workspaces and assets, page controls moved into one bar, and the Overview leads with its graphs.
**Why:** the user's choice of look. It also keeps the point of D69: colour that appears only on data always
means something.
**How states stay readable:** by word, icon and weight (outline, tint, solid white). Gains and losses in
text keep their + or − sign, and gains are brighter.
**Graph colours:** the usual green and red failed the colour-blind check on black, so up is teal.
**Motion:** plain CSS and small hooks in `src/lib/motion.ts`, no library; off under `prefers-reduced-motion`.

### D71. A forecast diary, kept apart from the reported results

**Choice:** a daily run (`scripts/diary.py`, 06:15 through macOS launchd) downloads prices, saves that day's
forecasts and scores earlier ones after 5 and 20 sessions. It has its own folder, `data/diary`, with a copy of
the database that it keeps up to date, so the app's data and the reported results do not move.
**Why:** it tests the forecasts on days nobody had seen when the models were built.
**Rules:** a forecast counts only if it was saved before that market's next opening. Market holidays are not
known to the code, so the next weekday is assumed; this can only make the rule stricter. Crypto has until the end
of the next UTC day, and its exact time is kept. Later sessions without a forecast are listed as missed.
**Nothing changes afterwards:** database triggers refuse updates and deletions, and every run's hash covers its
forecasts and the run before. This shows accidental or casual changes. It is not proof against someone who
rewrites the whole file, because no outside party holds a copy.
**Scores:** ranges by the share of prices inside (80% is the target), volatility by QLIKE against the EWMA guess,
direction by log loss against the 2010 to mid 2022 outcome shares. Returns are measured within the newest price
series, so dividend adjustments cannot distort them.
**Limits:** about 60 sessions by the end of March 2027 give roughly 12 separate 5-session periods and 3 separate
20-session periods. That is a fair look at the ranges and too little to show that a direction model works.
