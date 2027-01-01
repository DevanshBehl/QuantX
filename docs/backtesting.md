# Risk management and backtesting (Modules F and G)

Code: `backend/app/risk/` (`levels.py` stops / targets, `measures.py` volatility, drawdown and
share sizing, `portfolio.py` portfolio overview and limits) and `backend/app/backtesting/`
(`engine.py` the event loop and the buy-and-hold benchmark, `metrics.py`). Walk-forward
predictions, the full metric set (bootstrap, deflated Sharpe, random baseline, cost
sensitivity) and the backtest API arrive in Week 10.

Risk numbers depend **only on prices and the risk settings, never on model probabilities**.

## Risk (plan §15)

| Measure | Rule (defaults) |
|---|---|
| Historical volatility | std of the last 20 / 60 daily log returns × √252 (crypto √365) |
| Stop / target (long) | entry − 2·ATR(14) / entry + 3·ATR(14), so risk/reward = 1.5 |
| Position size | shares = ⌊equity × 1% / (entry − stop)⌋, at most 20% of equity; fractional for crypto |
| Moderate manipulation risk | size × 0.5 |
| Drawdown | DD_t = equity_t / max_{s≤t} equity_s − 1 |
| Portfolio | exposure per asset, gross exposure, cash, open risk (Σ distance to stop × shares), volatility from 60 days of returns, drawdown, limit breaches (20% per asset, 100% gross, 5 positions, no negative cash) |

The portfolio drawdown replays **today's holdings** over the last year (D42), because the API
does not know the account's history. `GET /risk/{symbol}` and `POST /risk/portfolio` serve these.

## The backtest engine (plan §16.1–16.2)

An event loop over daily bars. For each date, for each asset that trades that day:

1. **Orders queued after the previous close fill at today's open.** Buys pay open·(1 + s),
   sells receive open·(1 − s). Commission c is charged on the notional of each side. If cash is
   short, the buy is shrunk.
2. **Stops and targets** are checked on the bar's high and low. A gap through the stop fills at
   the (worse) open. If stop and target are both touched, the stop is assumed first.
3. **Time exit** after 5 bars (the prediction horizon), at the next open (D39).

Then every position is marked to the latest close (equity = cash + positions, checked by a test
every day), and that day's signals queue orders for the next open. **A signal on day t can
never fill on day t.**

| Assumption | Rule |
|---|---|
| Costs | 10 bps commission + 5 bps slippage per side (crypto: 10 + 10) |
| Entry size | fixed-fractional on the signal day's ATR and equity (D40); stop and target are set from the actual fill |
| Liquidity | order ≤ 1% of the 20-day average dollar volume; the cut is logged |
| Limits | ≤ 5 positions, gross exposure ≤ 100% (no leverage), one position per asset |
| HOLD / NO TRADE | no new orders; existing stops and targets stay in force |
| Shares | whole shares; fractional (8 decimals) for crypto |
| End of run | open positions closed at the last close, with costs |
| Shorts | not in this version (D38) |
| Benchmark | equal-weight buy-and-hold of the same assets, bought at the first open with the same entry costs |
| Exit reasons | `sl` (stop), `tp` (target), `time`, `signal`; positions still open at the end are closed and stored with no reason (D48) |

Every cut or skipped order (`cash`, `liquidity`, `exposure`, `max_positions`, `no_atr`,
`size_zero`) is in `Result.orders`, so a run shows *why* it traded less than its signals asked.

## Metrics so far (plan §16.3)

Total return, CAGR (calendar time), Sharpe and Sortino (annualized by the curve's own
observations per year, D41), volatility, max drawdown, number of trades, win rate, profit factor,
average trade return and holding time, exposure (share of days invested), average gross
exposure, commission, slippage and turnover.

**A sanity run** (not a strategy) shows the engine on real bars. Signalling BUY on SPY, AAPL and
BTC every day of 2020–2021 made 331 trades (244 time exits, 56 stops, 28 targets), at a total
return of +28.5%, Sharpe 1.19 and max drawdown −11%. It held about 39% of equity on average and
paid **$19.5k in costs** on 118× turnover. Equal-weight buy-and-hold of the same three assets
returned +247%, almost all from BTC. Trading every week is expensive.

## Walk-forward predictions (plan §16.2, Week 10)

A backtest must only use forecasts that could have been made at the time. The registered model
was fitted on 2010–2020 and calibrated on 2021–22, so its probabilities for those years are
in-sample. `ml/training/walk_forward.py` therefore re-runs the active model's *recipe* (model
type, hyper-parameters, calibration method) once per year Y:

1. **fit** on labelled rows whose label window ends before 1 January Y−1 (expanding window);
2. **calibrate** on year Y−1 (embargoed), judging reliability on its last quarter;
3. **predict** every row of year Y, then apply abstention with that fold's feature ranges and
   reliability verdict, and estimate the per-class mean returns μ on the calibration rows.

The predictions (all 26 assets, 2016 → today; the first fold fits on 2010–2014) and per-fold metadata are saved as files under
`ml/artifacts/walkforward/wf-YYYYMMDD-sha7/` (D46); `/predictions/{symbol}/history` serves them.
Folds that calibrate on locked test-period data (2023 on) are predicted but their numbers are
withheld until the final evaluation (D44). [Fold results](../ml/evaluation/walk_forward.md).

## Statistics (plan §16.3–16.4)

`app/backtesting/stats.py`, on the daily returns of the equity curve:

| Statistic | Method |
|---|---|
| Sharpe 95% CI | moving-block bootstrap, 20-day blocks, 1,000 resamples |
| Sharpe standard error | Lo (2002): √((1 + SR²/2) / T), annualized |
| Deflated Sharpe ratio | Bailey and López de Prado (2014), with 28 configurations tried (D47) |
| Cost sensitivity | the same signals at 0 / 10 / 25 / 50 bps per side |
| Random baseline | 100 runs of random signals with the same number of BUYs per asset, placed on days the strategy could have traded; the strategy's percentile among them |

## Performance

`scripts/benchmark.py` measures the plan's targets on the real database and writes
[performance.md](performance.md): a 10-year single-asset backtest takes about 25 ms (target
< 10 s), cached API reads have a p95 under 60 ms (target < 300 ms), and a cold universe scan
about 12 s (target < 60 s).

## Running a backtest

- **Report:** `backend/.venv/bin/python ml/evaluation/backtest_report.py` backtests the
  development period (2016-01-01 → 2022-06-30, 6.5 years out of sample) on all 26 assets and writes
  [`ml/evaluation/backtest.md`](../ml/evaluation/backtest.md). `--final` adds the test period
  (Week 13 only).
- **API:** `POST /api/v1/backtests` with symbols, dates (≥ 1 year), capital, costs, risk
  settings, optional threshold overrides and `reliability_gate`, returns `202 {run_id, job_id}`.
  Poll `GET /jobs/{job_id}`, then read `GET /backtests/{run_id}` (metrics, statistics, equity and
  benchmark curves) and `GET /backtests/{run_id}/trades` (paged). Every run says
  `includes_test_period` when its end date is past the calibration split. The API runs 20
  random-baseline seeds instead of 100, to stay interactive.

## Results on the development period (Week 10)

**As designed, the system does not trade.** Every walk-forward fold failed the reliability rule
(mostly too little skill over climatology), so every decision is NO TRADE and the equity stays
at $100,000. The plan treats this as a valid outcome: the gate exists to stop an uncalibrated
model from trading.

A **research variant** with the reliability gate switched off (everything else unchanged: the
manipulation veto, the other abstention reasons, thresholds, costs and limits) shows what the
signals would have done. Over 6.5 years (2016 to mid-2022) and 26 assets it made 61 trades and
lost 10.1% (Sharpe −0.33, CI −1.13 to 0.66), while equal-weight buy-and-hold returned +632%
(+249% before the D59 correction) and SPY +111%. Its deflated Sharpe is 0.001, and it beats only 28% of random signal sets of the
same size. Even without costs it loses 6.8%. Stops (22 of 61 exits) did most of the damage.
Note that the thresholds were chosen on 2020, inside this period, which flatters the variant if
anything.

(The first version of this report started in 2019 and covered 3.5 years: −8.4% over 39 trades.
The plan asks for at least five years out of sample, so the walk-forward now starts in 2016,
D52.)

The conclusion matches the calibration results: the direction model has no exploitable edge at
a five-day horizon, and the reliability gate correctly keeps it from trading.

## Simple strategies on funds outside the US

Code: `app/backtesting/fund_strategies.py`, `GET /funds/{symbol}/backtest`; tests:
`test_fund_strategies.py`; results: [fund_backtests.md](../ml/evaluation/fund_backtests.md).

This is a separate, model-free simulator for the seven global index funds. Each rule is fully in the fund
or fully in cash, buys whole shares, and pays the same 10 + 5 bps each way as the main engine. It
decides on one day's close and trades at the next day's close, because the opening prices of the
Indian funds are unreliable (D66).

| Rule | Holds the fund when |
|---|---|
| Buy and hold | always |
| Above 200-day average | the close is above its 200-day average |
| 50-day above 200-day average | the 50-day average is above the 200-day average |

The gap to buy and hold is the difference in yearly log growth, with a 95% interval from resampling
20-day blocks of both curves together. The dashboard says "better" or "worse" only when the whole
interval is on one side of zero.
