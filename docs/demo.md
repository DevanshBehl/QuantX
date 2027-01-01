# Demo script (about 16 minutes + questions)

The plan's demonstration (plan §26), mapped to the built workspaces. Run it from a machine
that already has the data and models (`scripts/bootstrap.sh`, about 6 minutes), so the demo does
not depend on the network. Backup screenshots of every step are in
[`final_report/screenshots/`](final_report/screenshots/); regenerate them with
`E2E_SCREENSHOTS=docs/final_report/screenshots scripts/e2e.sh`.

## Before the audience arrives

1. `scripts/dev.sh`, then open http://localhost:5173 in a 1440-px-wide window.
2. Load every workspace once: the first request builds the in-memory caches (about 15 s);
   after that every page answers in well under a second.
3. Rehearsal check: `scripts/e2e.sh` (about a minute, against a copy of the database) must
   report all checks passed.
4. Have a terminal ready in the repository root for step 9.

## The run

| Step | Time | Where | Show | Say |
|---|---|---|---|---|
| 0 | 0:30 | `/` landing page | Headline, the four capabilities, the limitation statement | A research environment: historical data, model estimates labelled as such, simulated trading only |
| 1 | 1:00 | `/app` Overview | Data date, decisions (all NO TRADE), alerts, model health (UNRELIABLE), data health, market breadth | Everything carries its data nature and date; the model has failed its reliability rule, so the system refuses to trade |
| 2 | 2:00 | `/app/assets/AAPL` Asset Research | Candles and volume, SMA/Bollinger, RSI and MACD panes, alert arrows, data-quality panel | Validated daily data from a hashed snapshot; nothing intraday or live |
| 3 | 3:00 | `/app/surveillance/GME?date=2021-02-02` Market Surveillance | GME's CRITICAL January 2021 episode: layer contributions, z-scores, rules fired, price and SAS timeline; then the detector card's synthetic results (recall 0.94 at 0.47 alerts per asset-year) | Explainable score; on injected pump-and-dumps it meets its target; but real CRITICAL episodes include earnings news and a market-wide shock, so an anomaly is never proof of manipulation (see [case studies](case_studies.md)) |
| 4 | 3:00 | `/app/predictions/SPY` Predictive Research | Probability bar and abstention reasons; LR vs XGBoost vs climatology; reliability diagrams; the failed reliability rule; coverage curve | Probabilities are measured before they are trusted; a 1% edge over base rates, and calibration broke in the 2022 bear market |
| 5 | 2:00 | `/app/decisions/AMC` Decision Intelligence | NO TRADE with its rationale and every BUY condition; then "Thresholds", lower θ buy to 0.30 and recompute | The engine does not force trades; changing thresholds only explores, and the system's own decision is shown beside it |
| 6 | 1:00 | `/app/risk/AAPL` Risk & Exposure | Sizing with the entry / stop / target ladder; add two simulated positions and evaluate | Risk is computed without the model; limits are checked |
| 7 | 2:00 | `/app/backtesting` | Start a 2016–2022 run for SPY, QQQ, AAPL, MSFT and BTC-USD with the gate off; while it runs, explain next-open fills and costs; then the equity curve vs buy-and-hold (log scale), results by period, deflated Sharpe and random baseline | A realistic, honest comparison: the signals lose to buy-and-hold, and the statistics say the result is indistinguishable from chance |
| 8 | 1:00 | `/app/indices` Market Indices | Nifty 50 against Nasdaq 100 and S&P 500; an unusual move; then the fund table with its NOT RELIABLE note | Indices are tracked only. The fund model is a separate experiment: a small edge up to 2020 that failed on 2022, so the page says not to act on it |
| 9 | 1:00 | Terminal | `cd backend && .venv/bin/python -m pytest -q tests/test_market_features.py tests/test_labels.py` (look-ahead tests), then `backend/.venv/bin/python scripts/reproduce.py` | No look-ahead, enforced by tests; the model rebuilds bit for bit from its snapshot |

## If something fails

- **A page shows "Backend offline":** restart `scripts/dev.sh`; switch to the screenshots meanwhile.
- **A backtest is slow:** open an earlier completed run from the list, or show
  [`ml/evaluation/backtest.md`](../ml/evaluation/backtest.md).
- **No network:** nothing in the demo needs it.

## Likely questions

- *Can it predict the Nifty 50?* Not reliably. An index cannot be bought, so the experiment used funds
  such as NIFTYBEES. It beat base rates by 0.8% up to 2020 and was 0.5% worse in the 2022 holdout.
- *Would a simple strategy have made money on the Nifty?* Yes, but less than holding: 12.3% a year for buy
  and hold on NIFTYBEES since 2014, against 7.2% and 4.8% for the two moving-average rules.
- *Can you predict anything well?* Volatility, in part: for US stocks over 5 sessions the formula had 8% less
  error than the best simple guess on later data. It failed for crypto, global funds and 20 sessions.
- *Did the Nifty beat the S&P 500?* Not over the last five years: +46% in rupees, but +16% in dollars,
  against +52% for the S&P 500. Switch "Growth compared" to USD to show it.
- *Why not use the same day's S&P 500 for India?* New York closes hours after Mumbai, so that would be
  using the future. Fund rows use the previous US session.
- *Did adding indices change your reported results?* No. They are kept out of the main models, and the
  26 assets' signals and scores were identical before and after.
- *Why does it never trade?* The reliability rule (ECE ≤ 0.05, beats climatology, curves within
  bootstrap bands) fails; trading anyway loses money (step 7).
- *Is GME manipulation?* The detector says the days were extremely unusual; the SEC staff report
  on early 2021 found retail sentiment, not manipulation, drove the move.
- *Could a better model fix it?* Perhaps with other data (news, order flow); with daily technical
  features the measured edge is about 1% of log loss. The test split is evaluated once, so the
  model was not tuned on it.
