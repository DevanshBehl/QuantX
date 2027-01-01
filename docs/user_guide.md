# User guide

How to use the QUANTX research environment. For installing it see the [README](../README.md);
for what the numbers mean see the [model card](model_card.md) and [detector card](detector_card.md).

QUANTX works on **historical daily data** and **simulates** decisions. It does not trade, connect
to a broker or give investment advice. Every panel says what kind of numbers it shows:

| Badge | Meaning |
|---|---|
| HISTORICAL | Observed market data (daily bars as stored) |
| MODEL ESTIMATE | Produced by a model: probabilities, anomaly scores, decisions |
| SIMULATED | The result of simulated trading: backtests, position sizes, portfolios |

The top bar shows the date of the newest stored bar ("Data as of"). Nothing is real-time.

## Starting

`scripts/dev.sh` starts the API and the dashboard. Open http://localhost:5173 for the landing
page, or http://localhost:5173/app for the workspaces. The left navigation collapses to icons
(button at the bottom); the "Open asset…" box in the top bar jumps to any asset.

## The ten workspaces

### Overview
A summary: assets covered and data date, today's decision counts, anomaly alerts in the last
30 days, the active model and whether it is reliable, data health (ingest reports, flagged bars,
stale assets), market breadth (every asset's five-day return) and the latest backtest.

### Market Scanner
Every asset in one table: last close and date, one- and five-day change, the probability bar
(UP / SIDEWAYS / DOWN, with numbers), the decision and the anomaly score. Click a column header
to sort (missing values always sort last), filter by decision or search a symbol, and remove
filters with their chips or "Reset". Click a row to open the asset.

### Market Indices
Nifty 50, Bank Nifty, Sensex, Nasdaq 100, S&P 500, Dow Jones, FTSE 100 and Nikkei 225 side by
side: last close, returns over 1 day to 5 years, volatility and distance below the one-year high.
"Growth compared" sets the chosen indices to 100 on the same week; click a row for an index's own
chart. Returns are in each index's own currency and mostly exclude dividends, so they are not
directly comparable with the dividend-adjusted funds (SPY, QQQ) elsewhere. "Unusual moves" lists
days that were rare against the index's own recent sessions: *unusual* is rarer than 1 day in 100 of
the reference period, *extreme* rarer than 1 in 1,000. The same days are marked on each index's
chart. An alert says a move was large, not why it happened or what comes next. Indices are **tracking
only**: no predictions, Suspicious Activity Scores, decisions, risk sizing or backtests. Refresh them with
`backend/.venv/bin/python scripts/ingest.py --indices`; change the list under `indices` in
`config/default.yaml`.

"Index funds outside the US" lists funds you can buy, such as NIFTYBEES.NS for the Nifty 50, with an
**experimental** estimate of the next five sessions. The estimate comes from a separate model that
failed the reliability rule ([report](../ml/evaluation/global_funds.md)), so it is not a reason to buy
or sell. An estimate needs recent SPY data: refresh the universe and the funds (`--funds`) together.
Click a fund for its risk page, where amounts are in the fund's own currency. A simulated portfolio can
mix currencies: enter each entry price in the asset's own currency and choose the portfolio's currency.
Its profit and loss leaves out what the currency itself gained or lost since you bought.

"Growth compared" can also show every index in one currency, which answers a different question: what
the market gave an investor who counts in that currency. Refresh the rates with
`scripts/ingest.py --currencies`.

### Asset Research
Daily candlesticks and volume for one asset with optional SMA 20/50, EMA 12/26 and Bollinger
overlays, RSI and MACD panes, and arrows for anomaly alerts. Choose the range (6M to All). The
side panels show the latest model estimate, recent alerts, key numbers (close, ATR, volatility,
drawdown) and the data-quality report.

### Market Surveillance
Anomaly alerts across the universe (or one asset), filtered by minimum category and time window.
Select an alert to see its evidence: the score and category, each detector layer's contribution,
the robust z-scores, which of the six pattern rules fired, the price chart and score timeline
around the day, and a plain-language explanation. **An alert is not proof of manipulation**;
the limitation is shown on the page.

### Predictive Research
The latest probabilities for an asset and whether the model abstained (with its reasons), its
walk-forward (out-of-sample) history, and the model's evaluation: the reliability rule check by
check, metrics for each calibration method, logistic regression vs XGBoost vs climatology,
reliability diagrams, the confusion matrix, the coverage curve, abstention reasons and feature
importance. A probability is not a confidence level or an accuracy.

### Forecast Diary
Once a day the app's forecasts are saved before the next session opens: direction, volatility and likely
price ranges for every asset and fund. Five and 20 sessions later each one is scored next to a simple
guess. Saved forecasts cannot be changed, and sessions without a forecast in time count as missed.

Start the daily run with `backend/.venv/bin/python scripts/diary.py schedule` (macOS, every day at 06:15;
after sleep it runs when the laptop wakes). `status` shows the last run, `run` runs it now and
`unschedule` stops it. The laptop must be on and online before a market opens again, otherwise that
market's session is missed. "Separate periods" is the honest sample size: neighbouring forecasts share
most of their days. The newest prices are used only here; the other pages keep the app's own data.

### Decision Intelligence
For each asset: the decision (BUY, SELL, HOLD or NO TRADE), the reason codes in the order the
engine applied them, every BUY condition with its value and threshold, the expected return before
and after costs, the entry / stop / target ladder and the anomaly risk. **NO TRADE is a normal
outcome**, explained like any other. "Thresholds" opens a drawer to recompute one decision with
other thresholds; the result is marked as exploration and the system's own decision is shown next
to it.

### Risk & Exposure
A position-size calculator (equity, risk per trade, stop and target as multiples of ATR), the
asset's volatility, ATR and drawdown history, the assumptions behind each number, and a
simulated portfolio: add holdings, press "Evaluate portfolio" and see exposure, cash, open risk to
stops, volatility, drawdown and any limit breaches. Nothing is stored.

"Volatility forecast" says how much each asset or fund is likely to move over the next 5 and 20 sessions,
**not which way**. The likely price range is meant to hold 8 in 10 outcomes, so about 2 in 10 fall outside
it. FORMULA marks forecasts from the fitted formula, shown only where it beat simple guesses on later data
(US stocks and ETFs, 5 sessions). SIMPLE marks a weighted average of recent moves
([report](../ml/evaluation/volatility.md)). Position sizes do not use the forecast.

### Backtesting
Run a backtest of the full system on out-of-sample (walk-forward) predictions: choose assets,
dates (at least a year), capital, costs, sizing and benchmark, and whether the reliability gate
is on (the system as designed) or off (a research variant). The run continues in the background
with a progress bar. Results show the equity curve against the benchmark (linear or log scale),
the drawdown, a metrics table, whether the result beats chance (Sharpe interval, deflated Sharpe,
random signals), cost sensitivity, results by period, trades on the price chart and the trade log.
A run that reaches past 30 June 2022 is marked TEST PERIOD: that data is reserved for the final
evaluation.

Below the form, **simple strategies** compares buying and keeping an index fund outside the US with two
moving-average rules, in the fund's own currency. Pick a fund and a period. No prediction model is used.
"No clear difference" means the gap to buy and hold could be chance. Taxes are not included.

## Common questions

**Why is every decision NO TRADE?** The active model fails the reliability rule (its probabilities
are not well calibrated enough), so the engine refuses to act on them. See Predictive Research.

**Why does an asset show "Not available"?** That value could not be computed (for example no
anomaly score before enough history exists). QUANTX never fills missing values with zero.

**How do I refresh the data?** `backend/.venv/bin/python scripts/ingest.py`, then restart the
API. Only finished trading sessions are stored.

**The page says "Backend offline".** Start the API (`scripts/dev.sh`, or
`cd backend && .venv/bin/uvicorn app.main:app`).
