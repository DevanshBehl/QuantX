# Technical indicators

Indicators summarize recent price behaviour in one number per day: trend (moving averages),
momentum (RSI, MACD), and volatility (Bollinger Bands, ATR). QUANTX uses them three ways: as
model features (Week 4), in the anomaly detector, and on the dashboard's Asset Analysis page.

Code: `backend/app/features/indicators.py`. Tests: `backend/tests/test_indicators.py`.

## Why implemented in-house

The usual library, `pandas-ta`, announced it might be archived in 2026. Indicators are about 150
lines of pandas, so QUANTX owns them. Every formula can be read in one file, warm-up behaviour
is explicit, and there is no fragile dependency. The `ta` library is still installed, but only
as a **test reference**.

## Rules every indicator follows

- **Causal.** The value on day *t* uses only days ≤ *t*. A property-based test cuts the price
  series at a random day and checks that no earlier value changes. If one did, the indicator
  would be peeking at the future, and any backtest using it would be fiction.
- **Warm-up is missing, not guessed.** Until an indicator has enough history its value is NaN
  (missing). For example, a 50-day average has no value for the first 49 days.
- **Contiguous input.** Inputs must have no missing values. Feature engineering splits a series
  at long gaps (the `AFTER_GAP` flag from Module A) before calling these functions. They raise an
  error on NaN instead of silently producing wrong numbers.

## Definitions

Notation: Cₜ, Hₜ, Lₜ = close, high, low on day *t*; *n* = window length.

| Indicator | Default | Formula | First valid row |
|---|---|---|---|
| **SMA** (simple moving average) | 20, 50 | mean of the last *n* closes | *n* − 1 |
| **EMA** (exponential moving average) | 12, 26 | seed = SMA of first *n*; then EMAₜ = EMAₜ₋₁ + α(Cₜ − EMAₜ₋₁), α = 2/(*n*+1) | *n* − 1 |
| **RSI** (relative strength index, Wilder 1978) | 14 | average gain G and loss L over *n* changes, seeded with simple averages, then Wilder smoothing (α = 1/*n*); RSI = 100 − 100/(1 + G/L) | *n* |
| **MACD** (Appel) | 12 / 26 / 9 | MACD = EMA12 − EMA26; signal = EMA9 of MACD; histogram = MACD − signal | 25 (MACD), 33 (signal) |
| **Bollinger Bands** (2001) | 20, ±2σ | middle = SMA20; bands = middle ± 2 × population std. dev. of the same 20 closes | 19 |
| **%b** | | (C − lower)/(upper − lower): 0 at the lower band, 1 at the upper | 19 |
| **Band width** | | (upper − lower)/middle | 19 |
| **True range** | | max(H − L, \|H − Cₜ₋₁\|, \|L − Cₜ₋₁\|); first row H − L | 0 |
| **ATR** (average true range, Wilder) | 14 | seed = mean of first *n* true ranges; then Wilder smoothing | *n* − 1 |

**How to read them**

- **RSI** near 70+ is traditionally "overbought" (strong recent gains) and near 30 "oversold".
  It only says how one-sided recent moves were, not what comes next.
- **MACD** above its signal line means short-term trend is strengthening relative to the longer
  one. The histogram shows the gap.
- **Bollinger** bands widen when volatility rises. A close outside the band (%b > 1 or < 0) is a
  move unusually large for the last 20 days.
- **ATR** is the typical daily range in price units. Module F uses it to place stop-losses: a stop
  2 ATR below entry sits outside normal daily noise.

**Scale.** RSI, %b and band width do not depend on the price level (multiply all prices by 37
and they are unchanged; tested). SMA, EMA, MACD and ATR are in price units. Features divide them
by the close to make them comparable across a $5 stock and a $500 one.

**Edge cases.** RSI is 100 when there are no losses in the window, 0 with no gains, and 50 when
the price did not move at all (rather than an arbitrary extreme). When 20 closes are identical,
the Bollinger band has zero width and %b is undefined (NaN).

## Seeding, and how correctness is checked

Recursive averages (EMA, RSI, ATR) need a starting value. QUANTX uses the **original
definitions**: start from the simple average of the first *n* values. Some libraries, including
`ta` for EMA and RSI, start from the very first value instead. The two versions differ at first,
but the difference shrinks by a constant factor every day (for RSI-14, by 1/14 per day). After a
few hundred days it is below 10⁻⁹.

So the tests use two independent references:

| Reference | What must match |
|---|---|
| A plain-Python loop written straight from the textbook formula | Every indicator, **exactly**, from its first valid row |
| The `ta` library | SMA, Bollinger and ATR exactly (same seeding); EMA, RSI and MACD to within 10⁻⁶ after a 300-day burn-in |

Run on the real snapshot (`ml/notebooks/01_eda.ipynb`, section 6), all 26 assets agree with `ta`
to within 5.4 × 10⁻¹⁰.

Other tests cover: RSI always in [0, 100], ATR ≥ 0, upper ≥ middle ≥ lower band, exact warm-up
lengths, very short series, flat prices, and rejection of NaN input and invalid windows.

## Using them

```python
from app.features.indicators import compute_indicators, rsi, atr

table = compute_indicators(bars)   # bars: one asset, sorted, columns high/low/close
# → sma_20 sma_50 ema_12 ema_26 rsi_14 macd macd_signal macd_hist
#   bb_upper bb_mid bb_lower bb_pctb bb_width atr_14
```

The column names match the dashboard API's indicator endpoint (plan §18.2), so the page can
display them directly.
