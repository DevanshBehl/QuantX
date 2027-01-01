# QUANTX: final report

**AI-powered market intelligence and probabilistic trading research.** University capstone,
14-week plan ([plan.md](../../plan.md)). This report summarises what was built, how it was
evaluated, what the results are, and where the system falls short. Detailed documents are linked
throughout; numbers come from the generated reports in `ml/evaluation/`.

> **The locked test split was evaluated once**, on 23 December 2026, after its choices were
> pre-registered ([`final_evaluation.md`](../../ml/evaluation/final/final_evaluation.md),
> `preregistration.json`, `LOCK.json`). Section 5 reports the development data (2010 – June 2022);
> section 6 reports the test period (July 2022 – December 2026). Section 7 describes index tracking and a
> fund experiment added afterwards; they change none of the results in sections 5 and 6.

## 1. Summary

QUANTX is a local research environment for daily market data. It ingests and validates price
history for 26 assets, scores every asset-day for unusual price-volume activity, estimates
calibrated probabilities that the price ends UP, SIDEWAYS or DOWN after five trading days, turns
those into simulated BUY / SELL / HOLD / NO TRADE decisions with stops, targets and position
sizes, and evaluates the whole chain with a realistic backtester. A FastAPI backend serves 30
endpoints, and a React dashboard presents them in nine workspaces. A later extension tracks eight
market indices and seven index funds listed outside the US.

Main findings:

1. **The anomaly detector meets its objective** (O2): on 130 injected pump-and-dump events it finds
   94% at the HIGH threshold with 0.47 alerts per asset-year on real data. On real data its most
   extreme episodes are the 2021 meme-stock events and genuine news, and none has a public finding
   of manipulation ([case studies](../case_studies.md)).
2. **The direction model has a real but tiny edge, and on the test split it meets its formal
   objective (O3).** XGBoost beats logistic regression and climatology on log loss, with calibration
   error 0.013 (limit 0.05). Its skill over the base rates is still only 1.3% of log loss. Both
   models still fail the full reliability rule, because their reliability curves leave the
   bootstrap bands. The gate therefore blocks every decision: **the system as designed does not
   trade**, in development or test.
3. **The gate is right: the forecasts have no economic value.** With the gate switched off, the
   signals lose 10.1% over 6.5 development years (buy-and-hold: +632%) and return +0.1% over 4.5
   test years on 17 trades (buy-and-hold: +94%). The deflated Sharpe ratio is 0.001 and 0.022
   respectively, and the test-period result sits at the median of random signals of the same size.
4. **The engineering targets are met:** next-bar execution, costs, no look-ahead (tested), every
   performance target with a wide margin, bit-for-bit reproducible models, and a clean clone ready
   in about six minutes.
5. **The approach did not carry over reliably to index funds outside the US** (section 7). A separate
   experimental model beat the funds' base rates by 0.8% of log loss in cross-validation, but was 0.5%
   worse than them on the 2022 holdout, so it is marked unreliable and feeds no decision. Two simple
   moving-average rules did not beat buy and hold on any of the seven funds either.

## 2. Objectives and outcomes

| # | Objective (plan §3) | Target | Outcome |
|---|---|---|---|
| O1 | Ingest and validate multi-asset daily data | ≥ 25 assets × ≥ 10 years; all stored rows pass validation | **Met for 24 of 26 assets**: 26 assets, 108,126 bars from 2010; ETH and DOGE start in Nov 2017 (Yahoo's history). Every stored bar passed validation; 3 unfinished-session bars rejected |
| O2 | Explainable 0–100 suspicious-activity score | Recall ≥ 0.80 at ≤ 1 false alert per asset-year (synthetic events) | **Met**: recall 0.94 at 0.47 alerts per asset-year (threshold 65) |
| O3 | Calibrated UP / DOWN / SIDEWAYS probabilities | XGBoost log loss < LR and < climatology on the test set; ECE ≤ 0.05 | **Met on the test set**: log loss 1.0735 (XGBoost) < 1.0765 (LR) < 1.0879 (climatology); ECE 0.013. Not met on the development holdout (ECE 0.064 / 0.070). The full reliability rule still fails (curves outside bands) |
| O4 | Explainable decisions | Every decision has probabilities, net return, stop, target, R:R, manipulation risk, explanation | **Met** (API schema and tests; Decision Intelligence workspace) |
| O5 | Model-independent risk management | Sizing, stops, exposure limits without the model | **Met** (`app/risk`, tested; Risk & Exposure workspace) |
| O6 | Realistic backtests | Next-bar execution, costs, slippage, 8 metrics + buy-and-hold | **Met**: plus bootstrap Sharpe CI, deflated Sharpe, cost sensitivity, random baseline, results by period |
| O7 | Professional dashboard | 8 pages, dark, responsive, data labelling | **Met**: the 8 planned pages plus Market Indices, checked in a real browser at 1280 and 768 px (`scripts/e2e.sh`) |
| O8 | Reproducibility | One command reproduces a training run with identical metrics | **Met**: `scripts/reproduce.py` rebuilds both models bit for bit |

## 3. Data (Module A)

Daily bars come from Yahoo Finance through a provider-independent interface (a CSV provider
replays snapshots offline). Every ingest is cleaned and validated (OHLC consistency, gaps,
duplicates, zero volume, unfinished sessions), stored in SQLite and written as a hashed snapshot.
Every model and backtest records the snapshot hash it used. The 26 assets are 4 index ETFs,
19 US stocks (including GME and AMC), and BTC, ETH and DOGE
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
| Total return | 0.0% (no trades) | −10.1% | +632.5% | +111.0% |
| Sharpe | n/a | −0.33 (95% CI −1.13 to 0.66) | 0.86 | 0.71 |
| Max drawdown | 0.0% | −18.4% | −77.9% | −33.7% |
| Trades | 0 | 61 | | |

The research variant's deflated Sharpe is 0.001, it beats 28% of 100 random signal sets of the
same size, and it still loses 6.8% with zero trading costs. Most of the losses come from stops
(22 of 61 exits). The thresholds were chosen on 2020, inside this period, which flatters the
variant if anything ([backtest.md](../../ml/evaluation/backtest.md)).

*Correction (D59).* The first version of this table gave equal-weight buy-and-hold as +249%.
The benchmark then started only once every asset had a price (November 2017, when ETH and DOGE
begin), so it covered a shorter period than the strategy. Fixed so that a later listing's share
waits in cash: +632%. The strategy's own numbers and the test-period results are unaffected.

### 5.4 Engineering

| Check | Result |
|---|---|
| Tests | 419 backend and 47 frontend tests; coverage 96% overall and on core modules (gate: 80%) |
| End to end | A pipeline test through the API, and 29 real-browser checks, covering every workspace at 1280 and 768 px |
| Performance (plan §6) | Cached API reads p95 ≤ 57 ms (< 300 ms); prediction 21 ms (< 1 s); 10-year backtest 24 ms (< 10 s); cold universe scan 12 s (< 60 s) ([performance.md](../performance.md)) |
| Reproducibility | Both models rebuilt bit for bit from their snapshot (`scripts/reproduce.py`) |
| Clean clone | Setup plus `scripts/bootstrap.sh` (download, tuning, calibration, walk-forward) ready in 6.3 min with cached packages |
| Dependency audit | npm: 0 vulnerabilities. Python: one in Pillow 13.0.0 (CVE-2026-137940), used only by matplotlib in the optional notebook extras; no fixed version was available at the time of the audit |

## 6. Results on the locked test split

30,433 labelled asset-days, 26 assets, 8 July 2022 – 12 December 2026. Every model, threshold and
setting was frozen and recorded before the split was read, and it was read once (D56).

### 6.1 Probability quality

| | Log loss | Skill vs climatology | Brier | ECE | Accuracy | ROC-AUC |
|---|---|---|---|---|---|---|
| Climatology (train + validation base rates) | 1.0879 | 0 | 0.6593 | 0.000 | 0.402 | 0.500 |
| Logistic regression, sigmoid (active) | 1.0765 | 0.0105 | 0.6512 | 0.026 | 0.416 | 0.564 |
| **XGBoost, sigmoid** | **1.0735** | **0.0132** | **0.6489** | **0.013** | **0.418** | **0.566** |

**Objective O3 is met:** XGBoost's log loss is below both logistic regression's and
climatology's, and its calibration error is within 0.05. Both models are better calibrated on
the test years than on the 2022 calibration holdout, which supports the explanation that the
first half of 2022 was an unusual regime.

**The reliability rule still fails** for both models. ECE and skill pass, but some reliability bins
lie outside their bootstrap bands; with 30,000 rows the bands are narrow enough to catch small
systematic errors. Every decision would therefore still be NO TRADE. The probability rules alone
would keep 12.8% of XGBoost's rows (accuracy 0.54) and 2.3% of logistic regression's (0.68),
against 0.42 overall.

Logistic regression stays the active model. It was chosen on the calibration holdout, and
switching to XGBoost because it did better on the test split would be selecting on the test set.

### 6.2 Walk-forward forecasts by year

Skill over climatology: +0.5% (second half of 2022), −2.3% (2023), +1.2% (2024), +2.1% (2025),
+0.6% (2026). The edge is unstable from year to year, which is consistent with no fold passing
the reliability rule.

### 6.3 Backtests (8 July 2022 – 17 December 2026, 26 assets)

| | As designed | Research: gate off | Buy and hold (equal weight) | Buy and hold SPY |
|---|---|---|---|---|
| Total return | 0.0% (no trades) | +0.1% | +93.5% | +95.4% |
| Sharpe | n/a | 0.02 (95% CI −0.58 to 0.73) | 0.78 | 1.00 |
| Max drawdown | 0.0% | −2.9% | −30.1% | −18.7% |
| Trades | 0 | 17 | | |

The research variant is flat: its deflated Sharpe ratio is 0.022, it beats 47% of 100 random
signal sets with the same number of BUYs, and costs decide its sign (+0.7% at zero cost, −1.4%
at 50 bps per side). Over the whole out-of-sample span the variant returns −2.1% (2016–2018),
−8.2% (2019–2020), 0.0% (2021 – June 2022, no trades) and +0.1% (test period). (In the
generated report's by-period table, the 2016–2018 benchmark reads −15.9%; with the D59 fix it is
+76.3%. No other figure is affected.)

### 6.4 Anomaly detector

The share of days at HIGH or above is 0.42% in development and 0.27% in the test period; at
CRITICAL it is 0.01% in both. The alert rate is stable (slightly lower), with three CRITICAL days
in the test period (GameStop, May 2024). There are no manipulation labels, so this checks
stability, not accuracy.

## 7. Extension: market indices and funds outside the US

This work was added after the final evaluation. It is kept apart from the main system: indices and
funds listed outside the US never enter the main models, detector, signals or backtests. The 26
assets' modelling dataset, signals and anomaly scores were identical before and after it was added.
The locked test split was not read again.

### 7.1 Tracking indices

The Market Indices workspace follows eight indices: Nifty 50, Nifty Bank, Sensex, Nasdaq 100, S&P 500,
Dow Jones, FTSE 100 and Nikkei 225. It shows returns, volatility and growth compared. An index cannot be
bought, so indices get no predictions, decisions or backtests (D61).

They do get alerts for unusual moves, from prices only. The Suspicious Activity Score does not fit
them: its rules look for pump-and-dump shapes, and Yahoo's index volume is often missing (D62). Ten
well-known shocks were listed before looking at the output; all 33 index-event pairs fall inside an
alert. These are the largest moves of the period, so this is a sanity check, not a measured recall
([detector.md](../detector.md#unusual-moves-in-market-indices)).

### 7.2 Experiment: does the direction model extend to funds outside the US?

**Data.** Seven funds can be bought and follow an index: NIFTYBEES, BANKBEES, JUNIORBEES and MON100
(India), ISF (London), EXS1 (Germany) and 2800 (Hong Kong). Two problems had to be solved first:

- *Look-ahead.* These markets close before New York, so SPY's close on the same date is still in the
  future. Fund rows use the last earlier SPY session (D63).
- *Wrong prices.* Yahoo quotes some funds at a tenth or a hundredth of their price for a few days around
  a split. Such bars are rejected (D64); the rule affects none of the 26 main assets.

**Method.** Four candidates were compared on fund rows only, with the main model's 4 walk-forward folds
(to 2020) and its tuned settings; nothing was tuned again. The one with the lowest log loss was
judged on the calibration holdout by the same reliability rule as the main model.

| Candidate | CV log loss | Skill vs the funds' base rates | Gain per row, 95% interval |
|---|---|---|---|
| Logistic regression, main assets only | 1.0783 | 0.0070 | 0.0012 to 0.0137 |
| **Logistic regression, main assets + funds** | **1.0775** | **0.0077** | 0.0023 to 0.0145 |
| Logistic regression, funds only | 1.0776 | 0.0076 | 0.0038 to 0.0144 |
| XGBoost, main assets + funds | 1.0802 | 0.0052 | −0.0001 to 0.0117 |

| Chosen model on the holdout (17 February – 23 June 2022, 604 rows) | Result | Rule |
|---|---|---|
| ECE | 0.086 | **fail** (≤ 0.05) |
| Skill vs base rates | −0.0047 | **fail** (> 0) |
| Reliability bins outside their bootstrap bands | 7 of 10 | **fail** (none) |

**Result.** Up to 2020 there is a small edge, about the size of the main model's. It did not hold on
the 2022 holdout, and neither sigmoid nor isotonic calibration helped. The experimental model is
therefore marked NOT RELIABLE in the dashboard and never produces a decision
([global_funds.md](../../ml/evaluation/global_funds.md)).

**How far this goes.** The three logistic candidates are too close to rank, and the chosen one's interval
slightly flatters it because it was picked as the best of four. The holdout is four months of a falling
market and the funds move together, so it cannot show how the model does in other periods. The
funds were also chosen today, which brings survivorship bias.

### 7.3 Would simple strategies have done better than holding the funds?

Two textbook rules, fixed before seeing any result, were compared with buy and hold on each fund from
January 2014 to December 2026, after 0.15% costs each way. No prediction model is involved. Trades use
closing prices, because Yahoo's opening prices for the Indian funds are often wrong (D66).

| Fund (own currency, per year) | Buy and hold | Above 200-day average | 50-day above 200-day |
|---|---|---|---|
| NIFTYBEES (Nifty 50) | **+12.3%** | +7.2% | +4.8% |
| BANKBEES (Nifty Bank) | **+14.2%** | +8.3% | +5.4% |
| JUNIORBEES (Nifty Next 50) | **+14.7%** | +7.9% | +6.8% |
| MON100 (Nasdaq 100) | **+21.2%** | +13.9% | +18.2% |
| ISF (FTSE 100)* | **+3.7%** | −4.4% | +0.8% |
| EXS1 (DAX) | **+7.6%** | +3.0% | +3.7% |
| 2800 (Hang Seng) | **+3.2%** | +1.5% | +0.1% |

\* Yahoo's prices for ISF leave out nearly all dividends, which understates every figure in its row.

Buy and hold grew fastest on all seven funds. Of the 14 comparisons, 5 are clearly worse than buy and
hold and the other 9 cannot be told apart from it. Costs are not the reason: neither rule wins on any
fund even with free trading. The 200-day rule did have a smaller deepest fall on 5 of 7 funds. These
markets mostly rose and the funds move together, so this is closer to one piece of evidence than
seven ([fund_backtests.md](../../ml/evaluation/fund_backtests.md)).

### 7.4 Currencies

Risk amounts for one asset are shown in its own currency. A simulated portfolio can mix rupees, dollars,
pounds, euros, Hong Kong dollars and yen, converted at stored daily rates.

Yahoo dates these rates one day late: Brexit's fall in the pound on Friday 24 June 2016 appears on the
Monday. After moving them back one day, they agree with US-listed currency funds on the same date
(correlation 0.92 to 0.94 since 2015, against about 0.1 before the correction) (D67).

Currency changes the answer. In the five years to December 2026 the Nifty 50 rose 46% in rupees but only
16% in US dollars, because the rupee fell from about 74.5 to 93.7 per dollar. Dividends are not included.

### 7.5 Experiment: can volatility be forecast?

How much a price moves is easier to predict than which way. One formula, based on each asset's past
volatility and daily ranges, was fitted for all 33 assets and funds. It had to beat four simple guesses
in walk-forward folds to 2020 and again on January 2021 to June 2022 (D68).

| Group | Sessions | Less error, folds | Less error, later data | Passed |
|---|---|---|---|---|
| US stocks and ETFs | 5 | 11.6% | 8.3% | yes |
| Crypto | 5 | 21.2% | −25.3% | no |
| Global index funds | 5 | 6.3% | 2.5% (interval includes zero) | no |
| US stocks and ETFs | 20 | 19.3% | −9.6% | no |
| Crypto | 20 | 28.3% | −49.2% | no |
| Global index funds | 20 | 13.4% | −16.0% | no |

Error is QLIKE, against the best simple guess of each period. The cross-validation gains were large
everywhere, and most did not survive: the formula was fitted on data ending in the COVID year and then
mostly forecast too much movement, and it missed the GME, AMC and DOGE surges of January 2021. The app
uses the formula only where it passed, and a labelled weighted average of recent moves elsewhere. The 80%
price ranges it shows held 78% to 82% of outcomes on the later data. The locked test split was not read.

## 8. Discussion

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

**The fund experiment points the same way.** The same features give a similarly small edge on seven
funds from other markets, and it fails on the same 2022 holdout. That fits the explanation above: the
limit is the information in daily prices, not the choice of US assets. One short holdout cannot prove it.

**Sensitivity to data.** A clean clone retrained on data downloaded on another day activated
XGBoost instead of logistic regression. Yahoo revises adjusted prices, so new downloads differ
slightly, and the two calibrated models are close enough for that to change which one wins.
Exact reproduction therefore depends on the pinned snapshot, which is why every model records
its snapshot hash.

## 9. Limitations

- **Data:** daily OHLCV only (no fundamentals, news, order book or intraday data); 26 assets
  chosen today (survivorship bias); Yahoo's unofficial, revisable data.
- **Detector:** OHLCV cannot reveal intent or detect spoofing, layering or wash trading; recall is
  measured on one stylised synthetic shape; there is no ground truth for real data.
- **Model:** one horizon (five days); non-stationary class frequencies; an edge too small to
  survive costs.
- **Backtests:** long only; whole shares; daily bars (intraday stop order is unknown, so a stop
  is assumed to hit first); the decision thresholds are in sample for 2019–2020.
- **Indices and funds:** portfolio profit and loss leaves out currency gains and losses; fund estimates are experimental and unreliable; the fund model
  was never evaluated on the locked test period; funds have no anomaly scores, and their strategy results leave out
  taxes.
- **Scope:** local, single-user, simulated only, by design (plan §2).

## 10. Ethics and safety

There is no order routing, broker integration or trading key anywhere in the code. Every view
labels historical, estimated and simulated numbers, shows the data date and carries the
disclaimer. Anomaly alerts never call anything manipulation, and synthetic events never leave the
evaluation code. Market data is used for academic research; snapshots are not redistributed in
the repository.

## 11. How to run and demonstrate it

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
