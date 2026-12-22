# Trading decision engine (Module E)

Code: `backend/app/decision/` (`engine.py` rules and explanations, `expected_return.py`,
`batch.py` for many rows), with the stop / target / sizing helpers in
`backend/app/risk/levels.py`. Threshold selection: `ml/training/select_thresholds.py`, report
[ml/evaluation/thresholds.md](../ml/evaluation/thresholds.md).

The engine turns one asset-day's calibrated probabilities, abstention status, anomaly score and
prices into **BUY, SELL, HOLD or NO TRADE**, with reason codes and an explanation. It is a
simulation aid, not investment advice. **While no model passes the reliability rule (currently
none does, see [models.md](models.md#calibration-and-abstention-week-7)), every live decision
is NO TRADE (`MODEL_UNRELIABLE`).** That is the intended behaviour.

## Rules (plan §14.3), checked in order

| # | Check | Outcome |
|---|---|---|
| 1 | The latest bar is flagged (zero volume, first bar after a gap), or the model is not reliable | NO TRADE (`DATA_QUALITY`, `MODEL_UNRELIABLE`) |
| 2 | Suspicious Activity Score ≥ 65 (HIGH / CRITICAL) | NO TRADE (`MANIPULATION_RISK`) |
| 3 | The prediction abstained | NO TRADE (`UNCERTAIN_PREDICTION`, with the abstention reasons) |
| 4 | P(UP) ≥ θ_buy, P(UP) − P(DOWN) ≥ δ, E[r_net] ≥ ρ_min, R:R ≥ 1.5 | BUY, unless RSI > 80 → HOLD (`RSI_OVERBOUGHT`) |
| 5 | P(DOWN) ≥ θ_sell, P(DOWN) − P(UP) ≥ δ, short E[r_net] ≥ ρ_min | SELL (exit a long), unless RSI < 20 → HOLD (`RSI_OVERSOLD`) |
| 6 | Otherwise | HOLD, naming the checks that failed on the side the model leans to |

A score of 40–64 (MODERATE) allows the trade but halves the position (`MANIPULATION_CAUTION`).

**HOLD vs NO TRADE.** HOLD: the inputs are valid but the edge is too small, so keep any position
as it is. NO TRADE: the system declines to act because the inputs are unreliable or risky.

## Expected return (plan §14.2)

    E[r]     = σ_t·√h · (p_up·μ_up + p_down·μ_down + p_side·μ_side)
    E[r_net] = E[r] − 2·(commission + slippage)        (round trip; a short uses −E[r])

μ_k is the mean forward return of class-k rows **in units of σ·√h**, the same volatility the
labels use. One pooled set of μ therefore fits calm and volatile assets alike (D34).

| μ (σ·√h units) | DOWN | SIDEWAYS | UP |
|---|---|---|---|
| training split (used to choose thresholds) | −1.33 | +0.02 | +1.24 |
| calibration split (used by the deployed engine) | −1.28 | +0.01 | +1.27 |

Costs: 10 bps commission + 5 bps slippage per side (equities and ETFs), 10 + 10 bps for crypto.
That is 30 and 40 bps per round trip.

## Stops, targets and size (plan §15)

Stop = entry − 2·ATR(14), target = entry + 3·ATR(14), so R:R = 1.5. Size = 1% of equity at
risk ÷ stop distance, capped at 20% of equity, halved under moderate manipulation risk. The
entry reference is the last close; a backtest fills at the next open.

## Thresholds, chosen on validation data (D35)

Final models were refitted on train + val, so the active model's recipe (logistic regression,
same C, sigmoid calibration) is rebuilt on the training split only. Its calibrator is fitted
on 2019, and the 27-point grid is compared on 2020 (6,648 asset-days):
θ ∈ {0.45, 0.50, 0.55} (θ_buy = θ_sell), δ ∈ {0.10, 0.15, 0.20}, ρ_min ∈ {0.2%, 0.3%, 0.5%}.
Among points with ≥ 50 BUY signals, the one with the highest mean net 5-day return per BUY wins.

| | θ | δ | ρ_min | BUY signals | Mean net return per BUY | Hit rate |
|---|---|---|---|---|---|---|
| **Chosen** | **0.45** | **0.10** | **0.5%** | 237 | **+0.82%** | 65% |
| Plan defaults | 0.50 | 0.15 | 0.3% | 179 | +0.51% | 64% |
| Buying every asset every day | | | | 6,648 | +0.32% | |

The chosen values are frozen in `config/default.yaml → decision` before any test backtest.

**Caveat.** This is one year (2020, a strong rebound), with overlapping 5-day windows, so the
gaps between nearby grid points are within noise. δ hardly matters, because the abstention
margin rule already removes close calls. θ = 0.55 leaves too few signals (73), and they lose
money. SELL signals are rare (≤ 22) and unprofitable as shorts, which supports the long-only
default backtest. The first real test is the walk-forward backtest in Weeks 9–10.

## Using it

```python
from app.decision.engine import Inputs, Thresholds, decide_config
from app.decision.expected_return import ClassReturns

mu = ClassReturns.from_dict(thresholds_json["class_returns"]["calib"])
signal = decide_config(Inputs(...), mu, cfg)
signal.decision, signal.reasons, signal.explanation
```

`app.decision.batch.make_inputs` builds `Inputs` for many dataset rows at once.
