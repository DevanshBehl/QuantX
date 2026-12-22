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
