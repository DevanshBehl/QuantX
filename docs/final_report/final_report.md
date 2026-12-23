# QUANTX: final report

**AI-powered market intelligence and probabilistic trading research.** University capstone,
14-week plan ([plan.md](../../plan.md)). This report summarises what was built, how it was
evaluated, what the results are, and where the system falls short. Detailed documents are linked
throughout; numbers come from the generated reports in `ml/evaluation/`.

> **Status of the locked test evaluation: not yet run.** Everything below is measured on the
> development data (2010 to June 2022). The test period (July 2022 onwards) is evaluated once by
> `ml/evaluation/evaluate_final.py`; its results will appear in
> [`ml/evaluation/final/final_evaluation.md`](../../ml/evaluation/final/final_evaluation.md) and
> in section 6 of this report.

## 1. Summary

QUANTX is a local research environment for daily market data. It ingests and validates price
history for 26 assets, scores every asset-day for unusual price-volume activity, estimates
calibrated probabilities that the price ends UP, SIDEWAYS or DOWN after five trading days, turns
those into simulated BUY / SELL / HOLD / NO TRADE decisions with stops, targets and position
sizes, and evaluates the whole chain with a realistic backtester. A FastAPI backend serves 23
endpoints, and a React dashboard presents them in eight workspaces.

Main findings:

1. **The anomaly detector meets its objective** (O2): on 130 injected pump-and-dump events it finds
   94% at the HIGH threshold with 0.47 alerts per asset-year on real data. On real data its most
   extreme episodes are the 2021 meme-stock events and genuine news, and none has a public finding
   of manipulation ([case studies](../case_studies.md)).
2. **The direction model has a real but tiny edge and is not reliable.** Its skill over climatology
   (the base rates) is about 1% of log loss. Its calibration error is 0.064 against a 0.05 limit,
   mostly because 2022 was a falling market the training years did not resemble. The reliability
   gate therefore blocks every decision: **the system as designed does not trade.**
3. **The negative result holds up when the gate is switched off.** Over 6.5 out-of-sample years
   (2016 to mid-2022) the same signals lose 10.1% while buying and holding the assets gains 249%.
   The deflated Sharpe ratio is 0.001, and they do no better than random signals of the same size.
4. **The engineering targets are met:** next-bar execution, costs, no look-ahead (tested), every
   performance target with a wide margin, bit-for-bit reproducible models, and a clean clone ready
   in about six minutes.

## 2. Objectives and outcomes

| # | Objective (plan §3) | Target | Outcome |
|---|---|---|---|
| O1 | Ingest and validate multi-asset daily data | ≥ 25 assets × ≥ 10 years; all stored rows pass validation | **Met for 24 of 26 assets**: 26 assets, 108,126 bars from 2010; ETH and DOGE start in Nov 2017 (Yahoo's history). Every stored bar passed validation; 3 unfinished-session bars rejected |
| O2 | Explainable 0–100 suspicious-activity score | Recall ≥ 0.80 at ≤ 1 false alert per asset-year (synthetic events) | **Met**: recall 0.94 at 0.47 alerts per asset-year (threshold 65) |
| O3 | Calibrated UP / DOWN / SIDEWAYS probabilities | XGBoost log loss < LR and < climatology on the test set; ECE ≤ 0.05 | **Pending the test evaluation.** On development data: **not met**. XGBoost trails logistic regression, both beat climatology narrowly, and calibrated ECE is 0.064 / 0.070 |
| O4 | Explainable decisions | Every decision has probabilities, net return, stop, target, R:R, manipulation risk, explanation | **Met** (API schema and tests; Decision Intelligence workspace) |
| O5 | Model-independent risk management | Sizing, stops, exposure limits without the model | **Met** (`app/risk`, tested; Risk & Exposure workspace) |
| O6 | Realistic backtests | Next-bar execution, costs, slippage, 8 metrics + buy-and-hold | **Met**: plus bootstrap Sharpe CI, deflated Sharpe, cost sensitivity, random baseline, results by period |
| O7 | Professional dashboard | 8 pages, dark, responsive, data labelling | **Met**: checked in a real browser at 1280 and 768 px (`scripts/e2e.sh`) |
| O8 | Reproducibility | One command reproduces a training run with identical metrics | **Met**: `scripts/reproduce.py` rebuilds both models bit for bit |

## 3. Data (Module A)

Daily bars come from Yahoo Finance through a provider-independent interface (a CSV provider
replays snapshots offline). Every ingest is cleaned and validated (OHLC consistency, gaps,
duplicates, zero volume, unfinished sessions), stored in SQLite and written as a hashed snapshot.
Every model and backtest records the snapshot hash it used. The 26 assets are 4 index ETFs,
16 US stocks (including GME and AMC), and BTC, ETH and DOGE
([data_pipeline.md](../data_pipeline.md), [data_analysis.md](../data_analysis.md)).

## 4. Method

**Features and labels.** There are 32 scale-free features built only from data available at each
close: trend, momentum, volatility, range, volume and market context. The label is the 5-day
direction against a volatility-scaled band, τ = 0.5 · σ20 · √5, which gives 26% DOWN, 40%
SIDEWAYS and 35% UP in training. Splits are by date across all assets (train 2010–2018,
validation 2019–2020, calibration 2021 – June 2022, test July 2022 onwards), with a purge and a
5-day embargo between them. Tests prove no look-ahead in features, labels, detector and backtester
([features.md](../features.md)).

**Models (Modules C, D).** Climatology, L2 logistic regression and XGBoost were tuned by
walk-forward cross-validation on train + validation: 13 values of C and 50 XGBoost trials. Each
was calibrated on the calibration split (none vs sigmoid vs isotonic) and judged by a three-part
reliability rule on a held-out quarter. Seven abstention reasons turn weak, unreliable or
out-of-range forecasts into "no prediction" ([models.md](../models.md),
[model card](../model_card.md)).

**Detector (Module B).** Robust z-scores (Layer 1), six pump-and-dump rules (Layer 2) and a
trailing Isolation Forest (Layer 3) are combined into the 0–100 Suspicious Activity Score with
four categories and a plain-language explanation ([detector.md](../detector.md),
[detector card](../detector_card.md)).

**Decisions and risk (Modules E, F).** The decision engine applies, in order: data quality, model
reliability, a manipulation veto, abstention, then BUY / SELL conditions on probabilities,
probability margin, expected net return after costs, and risk/reward. Stops and targets are
2 × and 3 × ATR, and sizing risks 1% of equity with a 20% per-asset cap. Thresholds were chosen
once on validation data and frozen ([decision_engine.md](../decision_engine.md)).

**Backtesting (Module G).** An event-driven engine fills orders at the next bar's open, with
commission and slippage, gap-aware stops and liquidity and exposure limits. Signals come from
walk-forward predictions: each year's model is fitted only on earlier years. The statistics are
a block-bootstrap Sharpe interval, Lo's standard error, the deflated Sharpe ratio (28
configurations tried), cost sensitivity and 100 random-signal runs
([backtesting.md](../backtesting.md)).

## 5. Results on the development data

### 5.1 Direction model

| | CV log loss (train + val) | Skill vs climatology | Holdout log loss (calibrated) | Holdout ECE |
|---|---|---|---|---|
| Climatology | 1.0802 | 0 | | |
| Logistic regression | **1.0716** | **0.0079** | **1.1018** | **0.064** |
| XGBoost | 1.0775 | 0.0025 | 1.1038 | 0.070 |

Both calibrated models fail the reliability rule (ECE above 0.05; 5 of 7 reliability bins
outside their bootstrap bands), while still beating climatology. Walk-forward folds tell the
same story every year from 2016 to 2022: skill between −2.1% and +2.7%, and no fold reliable
([walk_forward.md](../../ml/evaluation/walk_forward.md)). Abstaining helps a little: on the
18% of holdout rows whose top probability is at least 0.45, accuracy is 0.56 against 0.38 overall.

### 5.2 Anomaly detector

| Layers | Recall at 65 | Alerts per asset-year (real) |
|---|---|---|
| Combined | **0.94** | **0.47** |
| z-scores only | 0.98 | 1.89 |
| Rules only | 0.68 | 0.05 |
| Isolation Forest only | 0.98 | 1.73 |

Only the combination meets both targets. The seven CRITICAL episodes are discussed in the
[case studies](../case_studies.md).

### 5.3 Backtests (2016-01-01 to 2022-06-30, 26 assets, out of sample for every model)

| | As designed | Research: gate off | Buy and hold (equal weight) | Buy and hold SPY |
|---|---|---|---|---|
| Total return | 0.0% (no trades) | −10.1% | +249.4% | +111.0% |
| Sharpe | n/a | −0.33 (95% CI −1.13 to 0.66) | 0.75 | 0.71 |
| Max drawdown | 0.0% | −18.4% | −77.9% | −33.7% |
| Trades | 0 | 61 | | |

The research variant's deflated Sharpe is 0.001, it beats 28% of 100 random signal sets of the
same size, and it still loses 6.8% with zero trading costs. Most of the losses come from stops
(22 of 61 exits). The thresholds were chosen on 2020, inside this period, which flatters the
variant if anything ([backtest.md](../../ml/evaluation/backtest.md)).

### 5.4 Engineering

| Check | Result |
|---|---|
| Tests | 356 backend and 37 frontend tests; coverage 96% overall and on core modules (gate: 80%) |
| End to end | A pipeline test through the API, and 21 real-browser checks of every workspace at 1280 and 768 px |
| Performance (plan §6) | Cached API reads p95 ≤ 57 ms (< 300 ms); prediction 21 ms (< 1 s); 10-year backtest 24 ms (< 10 s); cold universe scan 12 s (< 60 s) ([performance.md](../performance.md)) |
| Reproducibility | Both models rebuilt bit for bit from their snapshot (`scripts/reproduce.py`) |
| Clean clone | Setup plus `scripts/bootstrap.sh` (download, tuning, calibration, walk-forward) ready in 6.3 min with cached packages |
| Dependency audit | npm: 0 vulnerabilities. Python: one in Pillow 13.0.0 (CVE-2026-137940), used only by matplotlib in the optional notebook extras; no fixed version was available at the time of the audit |

## 6. Results on the locked test split

*Pending.* Run `backend/.venv/bin/python ml/evaluation/evaluate_final.py --confirm` once. It
records what is evaluated before reading the test rows, then reports objective O3, the
reliability rule on test data, the walk-forward forecasts, test-period backtests with deflated
Sharpe and cost sensitivity, and the detector's alert rate
([models.md](../models.md#the-final-evaluation-on-the-locked-test-split-week-13)).

## 7. Discussion

**Why the model fails.** A five-day direction forecast from daily technical features has very
little signal left: the features summarise information the market has already priced. Strong
regularisation (C = 0.0003) and an XGBoost of only
60 trees are what the tuning chose, a sign
that more flexible models found only noise. Calibration then fails on the 2022 holdout because
class frequencies shifted with the bear market. This is the regime dependence the plan warned
about.

**Why this is a useful result.** The system was built to refuse to act on a forecast it cannot
trust, and it does. Its reliability rule, abstention and backtests agree, and the backtest with
the gate removed confirms that the refusal avoided losses. A neutral or negative result,
reported with its uncertainty, is the outcome the methodology is designed to make visible.

**Sensitivity to data.** A clean clone retrained on data downloaded on another day activated
XGBoost instead of logistic regression. Yahoo revises adjusted prices, so new downloads differ
slightly, and the two calibrated models are close enough for that to change which one wins.
Exact reproduction therefore depends on the pinned snapshot, which is why every model records
its snapshot hash.

## 8. Limitations

- **Data:** daily OHLCV only (no fundamentals, news, order book or intraday data); 26 assets
  chosen today (survivorship bias); Yahoo's unofficial, revisable data.
- **Detector:** OHLCV cannot reveal intent or detect spoofing, layering or wash trading; recall is
  measured on one stylised synthetic shape; there is no ground truth for real data.
- **Model:** one horizon (five days); non-stationary class frequencies; an edge too small to
  survive costs.
- **Backtests:** long only; whole shares; daily bars (intraday stop order is unknown, so a stop
  is assumed to hit first); the decision thresholds are in sample for 2019–2020.
- **Scope:** local, single-user, simulated only, by design (plan §2).

## 9. Ethics and safety

There is no order routing, broker integration or trading key anywhere in the code. Every view
labels historical, estimated and simulated numbers, shows the data date and carries the
disclaimer. Anomaly alerts never call anything manipulation, and synthetic events never leave the
evaluation code. Market data is used for academic research; snapshots are not redistributed in
the repository.

## 10. How to run and demonstrate it

[README](../../README.md) (setup, `scripts/bootstrap.sh`, `scripts/dev.sh`),
[user guide](../user_guide.md), [demo script](../demo.md) (backup screenshots in
[`screenshots/`](screenshots/)).

## References

The academic and documentation references are listed in plan §27; the ones this work relies on
directly are the XGBoost (Chen & Guestrin, 2016), Isolation Forest (Liu, Ting & Zhou, 2008),
calibration (Platt, 1999; Zadrozny & Elkan, 2002; Niculescu-Mizil & Caruana, 2005; Guo et al.,
2017), Brier (1950), purging and embargo (López de Prado, 2018), deflated Sharpe (Bailey &
López de Prado, 2014), Sharpe statistics (Lo, 2002), pump-and-dump detection (Kamps & Kleinberg,
2018; La Morgia et al., 2020, 2023) and model-card (Mitchell et al., 2019) papers.
