# Features, labels and splits

How a snapshot becomes the table a model learns from: one row per asset per day, with 32
features, a label saying what happened next, and the data split the row belongs to.

| Step | Code | Tests |
|---|---|---|
| Features | `backend/app/features/market_features.py` | `test_market_features.py` |
| Labels | `backend/app/features/labels.py` | `test_labels.py` |
| Splits | `backend/app/features/splits.py` | `test_splits.py` |
| Whole dataset | `backend/app/features/feature_pipeline.py` | `test_feature_pipeline.py` |

```python
from app.core.config import get_config
from app.data.loader import load_snapshot
from app.features.feature_pipeline import build_dataset
from app.features.splits import select

ds = build_dataset(load_snapshot(), get_config())
train = select(ds.usable, "train")      # rows with features, a label, and split == train
today = ds.latest                        # newest row per asset: what live prediction uses
```

## Features (plan §10.2)

Two rules hold for every feature, and tests enforce both:

- **Causal.** The value on day *t* uses only bars up to *t*. Tests cut the data at random days,
  rebuild, and check that nothing earlier changes, for single assets and for the whole dataset.
- **Scale-free.** Every feature is a ratio, return, z-score or correlation, never a raw price or
  share count. Multiplying all prices by 37, or all volumes by 1,000, changes no feature. This
  is what lets one model learn from a $5 stock, a $500 ETF and Bitcoin at once.

| Group | Features | Meaning |
|---|---|---|
| Trend | `sma_ratio_10/20/50`, `ema_ratio_12/26` | How far the close is above (+) or below (−) its moving average |
| | `sma_20_50_cross` | SMA20 / SMA50 − 1: the short trend relative to the longer one |
| Momentum | `rsi_14` | RSI scaled to 0–1 |
| | `macd_hist_norm` | MACD histogram divided by the close |
| | `mom_5/10/20` | Simple return over 5, 10, 20 bars |
| Volatility | `bb_pctb`, `bb_width` | Position within, and width of, the Bollinger Bands |
| | `atr_pct_14` | ATR as a fraction of the close |
| | `hv_10/20/60` | Standard deviation of daily log returns × √252 |
| | `vol_ratio_10_60` | hv10 / hv60: is volatility expanding? |
| Returns | `logret_1`, `ret_5/10/20` | Log return over 1, 5, 10, 20 bars |
| Range | `hl_range` | (high − low) / close |
| | `gap` | Today's open vs. yesterday's close |
| Volume | `vol_chg_1` | ln(Vₜ / Vₜ₋₁) |
| | `vol_ratio_20/60` | Today's volume / average volume over 20 or 60 bars |
| | `vol_z_20` | z-score of log volume over 20 bars |
| Price-volume | `pv_corr_20` | Correlation of daily returns with volume changes over 20 bars |
| | `obv_slope_20` | Slope of On-Balance Volume over 20 bars ÷ average volume (> 0: volume concentrated on up days) |
| Market | `spy_ret_5`, `spy_hv_20` | SPY's 5-day log return and 20-day volatility |

Indicator definitions are in [indicators.md](indicators.md).

**Warm-up.** A feature is missing (NaN) until it has enough history. Every feature exists from
the 61st bar of a series (`hv_60` needs 60 returns). Rows with any feature missing have
`has_features = False`.

**Gaps.** A bar flagged `AFTER_GAP` by Module A starts a new segment, and features restart
there with a new warm-up. No rolling window ever spans a long data gap. The real snapshot has
no such gaps today, but the rule is tested.

**Zero volume.** Zero-volume days are left out of volume averages. `vol_chg_1` is the exact log
ratio whenever both volumes are positive. Next to a zero volume it adds 1 share to each side
(`VOLUME_EPS`) so the value stays finite.

**Market context on non-trading days.** Crypto trades on weekends and US holidays, when SPY has
no bar (31% of crypto rows). These rows take the latest SPY values already known, e.g.
Friday's on a Saturday (an *as-of* join). This never uses the future: SPY's close is final at
16:00 New York, before the crypto day ends at midnight UTC. See decision D15.

**Markets that close before New York** (funds listed in India, Europe or Hong Kong). SPY's value of the
same date is not known yet, so these rows take the last *earlier* SPY session, at most 7 days old. An
asset's time zone decides which rule applies. The 26 main assets are unaffected. See decision D63.

**Not included.** The optional `dow` (day-of-week) feature from the plan is left out (D18).

## Labels (plan §10.3)

The model predicts the direction of the next *h* bars:

    r(t, h) = ln(C[t+h] / C[t])           forward log return
    τ(t)    = k · σ20(t) · √h              threshold (vol_scaled mode)
    label   = UP if r > τ, DOWN if r < −τ, else SIDEWAYS        coded DOWN=0, SIDEWAYS=1, UP=2

σ20(t) is the standard deviation of the last 20 daily log returns ending at *t*, so the
threshold uses only what is known on day *t*. `labels.py` is the only code allowed to look
forward (`shift(-h)`), because a label is, by definition, about the future.

A label is missing for the last *h* bars of each asset (the future is unknown), during the
first 20 bars (no σ20 yet), and where the window would cross a data gap. Each label stores
`label_end`, the date of bar *t + h*, which the splitter uses for purging.

**Horizon counts bars.** h = 5 is a trading week for stocks and 5 calendar days for crypto
(D16).

### Chosen settings: h = 5, vol_scaled, k = 0.5

Class balance on the training split (all 26 assets, snapshot `2026-12-18`, `db51056f…`):

| h | k | DOWN | SIDEWAYS | UP |
|---|---|---|---|---|
| 1 | 0.50 | 26.1% | 43.4% | 30.5% |
| 5 | 0.25 | 34.1% | 20.6% | 45.3% |
| **5** | **0.50** | **25.7%** | **39.5%** | **34.8%** |
| 5 | 0.75 | 19.2% | 55.4% | 25.4% |
| 5 | 1.00 | 14.1% | 67.9% | 18.0% |
| 10 | 0.50 | 24.9% | 38.8% | 36.2% |

Why these settings:

- **k = 0.5** keeps all three classes well populated: no class falls below a quarter of the
  rows. At k = 1 SIDEWAYS takes two thirds of the rows and the model could do well by always
  saying "sideways". At k = 0.25 SIDEWAYS becomes the rare class.
- **h = 5** sits between noise and staleness. One-day direction is close to a coin toss (EDA
  §3: lag-1 autocorrelation −0.045), while 10 days moves further from the information in the
  features. The class balance hardly depends on *h* because τ grows with √h. A week also suits a
  daily-bar system that trades at the next open.
- **vol_scaled, not fixed.** With a fixed 1% threshold, SIDEWAYS covers 45% of DIA's weeks but
  12% of AMC's. At 2% the range is 23% (TSLA) to 74% (DIA). The label would mostly reflect
  each asset's volatility rather than its direction. With vol_scaled thresholds, SIDEWAYS covers
  37–46% for every asset.

**Balance over time and by asset type** (usable rows, h = 5, k = 0.5):

| | DOWN | SIDEWAYS | UP |
|---|---|---|---|
| train (2010–2018) | 26.0% | 39.5% | 34.6% |
| val (2019–2020) | 22.9% | 42.8% | 34.3% |
| calib (2021–mid 2022) | 28.8% | 39.4% | 31.8% |
| test (mid 2022–2026) | 27.5% | 40.2% | 32.4% |
| ETFs | 24.7% | 37.9% | 37.4% |
| Equities | 26.6% | 39.9% | 33.6% |
| Crypto | 26.6% | 45.0% | 28.3% |

UP outnumbers DOWN, as expected in a rising market. The shares shift between periods
(validation has the fewest DOWN weeks), so the class-prior ("climatology") baseline in Week 5
must be fitted on train only and judged out of sample.

## Splits (plan §11.3)

Rows are split **by date**, the same way for every asset, and never shuffled:

| Split | Dates | Use | Usable rows |
|---|---|---|---|
| train | ≤ 2018-12-31 | Fit models | 51,666 |
| val | 2019 – 2020 | Tune and choose models | 13,565 |
| calib | 2021 – 2022-06-30 | Fit probability calibration | 10,043 |
| test | after 2022-06-30 | **One** final evaluation | 30,433 |

Two safeguards act at each boundary:

- **Purge.** A row whose label window ends after its own split's last day is removed: the
  last 5 bars before each boundary. Otherwise training would contain outcomes from the
  validation period. 390 rows.
- **Embargo.** The first 5 business days after each boundary are removed as well, a buffer
  against short-range dependence between neighbouring days. Crypto weekend days inside that
  window are removed too. 339 rows.

**The test split is locked.** `select(frame, "test")` raises `TestSetLocked` unless called with
`confirm_final=True`, and every such access is logged as a warning. Only the final evaluation
(Week 13) may read it.

**Walk-forward folds** for tuning (`walk_forward_folds`) cut train + val into *n* + 1 equal date
blocks. Fold *i* trains on blocks 0…*i* and validates on block *i* + 1. The same purge and
embargo apply at each fold boundary.

## The dataset

`build_dataset` returns a `Dataset` with:

| Field | Contents |
|---|---|
| `frame` | Every asset-day (108,126 rows): `symbol`, `asset_type`, `date`, the 32 features, `fwd_ret`, `tau`, `label`, `label_end`, `has_features`, `has_label`, `split`; sorted by date, then symbol |
| `usable` | Rows with features, a label, and a real split (105,707 rows) |
| `latest` | Each asset's newest row with features: what live prediction uses (it has no label yet) |
| `snapshot_sha256`, `params` | The exact data and label/split settings, for model metadata |

Building the full dataset from a snapshot takes about 0.3 s.
