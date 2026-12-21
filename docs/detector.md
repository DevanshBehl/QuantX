# Anomaly detector

Module B flags days whose price and volume behaviour is statistically unusual. It is built in
three layers that are combined into a Suspicious Activity Score from 0 to 100 (plan §12):

| Layer | What it looks at | Status |
|---|---|---|
| 1 · z-scores | How far today's return, volume, range and 5-day return are from the asset's own recent normal | **Built (Week 5)** |
| 2 · Pattern rules | Pump-and-dump shapes: sudden rise, volume spike, volatility expansion, reversal | Week 6 |
| 3 · Isolation Forest | Unusual *combinations* of signals, learned across all assets | Week 6 |
| Score | Weighted combination of the three, categories, explanations | Week 7 |

> **What this cannot do.** The detector sees only daily open, high, low, close and volume.
> Genuine news (earnings, mergers, index changes, market crashes, retail enthusiasm) produces
> the same patterns as manipulation. An alert is a statistical signal, **not evidence of
> manipulation**. Spoofing, layering and wash trading cannot be detected from this data.

Code: `backend/app/manipulation/zscores.py`. Tests: `backend/tests/test_zscores.py`.

## Layer 1: robust z-scores

For each bar, four signals are compared with the same asset's previous 60 bars
(`detector.lookback` in the config):

| Signal | Raw value | Unusual when |
|---|---|---|
| `z_ret` | 1-day log return | far from normal in either direction |
| `z_vol` | ln(volume) | high (low volume is not suspicious) |
| `z_range` | ln((high − low) / close) | high |
| `z_ret5` | 5-day log return (run-up or sell-off) | far from normal in either direction |

**Today is not part of its own baseline.** The 60-bar window ends yesterday, so a spike
cannot water down its own score.

**Robust, not classic, z-scores.** Returns and volume have fat tails (EDA §2). In a classic
z-score, (x − mean) / standard deviation, one extreme day inflates the standard deviation for
the next 60 days and hides the next extreme day. QUANTX uses the median and the median absolute
deviation (MAD) instead:

    z = 0.6745 × (x − median) / MAD

The factor 0.6745 makes it comparable to an ordinary z-score when data are normal. A test
shows the difference: a spike of 40 inside the window leaves the robust z of a later
4-standard-deviation move above 3, while the classic z falls below 2.

**Edge cases.**

- If more than half of the window is identical (MAD = 0), the mean absolute deviation is used
  instead.
- If the whole window is flat, the z-score is missing.
- A z-score needs at least 80% of the 60 bars to be present.
- Zero-volume days and days with high = low are left out of the volume and range signals.
- After a long data gap the baseline starts again.

Like the model features, everything is causal (tested by cutting the data at random days) and
scale-free (multiplying prices or volumes changes nothing).

### From four z-scores to one number

**z\*** is the most extreme of |z_ret|, |z_ret5|, and the upward side of z_vol and z_range.

**S_z** (Layer 1's share of the final score) turns z* into a number from 0 to 1. Two mappings
are available:

| Mapping | Formula | Used |
|---|---|---|
| `empirical` | Share of reference days (all assets, training period up to 2018) with a lower z* | **Default** |
| `normal` | 2·Φ(z*) − 1, the plan's formula | For comparison |

Why the plan's formula was replaced (decision D21): it assumes normally distributed z-scores.
Real ones have fat tails, so each signal reaches |z| ≥ 3 on 1–4% of days instead of 0.27%, and
the most extreme of four signals even more often. With the normal mapping S_z is ≥ 0.95 on about
a **quarter of all days**, so it cannot separate unusual days from ordinary ones. With the
empirical mapping, S_z ≥ 0.99 means "more extreme than 99% of history", and it happens on 1.3%
of days.

`fit_reference(bars, until=train_end)` builds the reference (52,108 asset-days). The same idea
is used for the Isolation Forest score in Layer 3.

### On real data

Snapshot `2026-12-18`, 60-bar lookback, empirical mapping:

| | z* | S_z |
|---|---|---|
| Reference quantiles (training period) | 90%: 2.7, 99%: 5.5, 99.9%: 9.3 | |
| GME, 22–29 Jan 2021 (meme-stock rally) | 6.6 – 11.1 | 0.995 – 0.999 |
| SPY, 9–13 Mar 2020 (COVID crash) | 7.0 – 17.4 | 0.996 – 1.000 |
| AAPL, an ordinary week (3–7 Jun 2019) | 0.9 – 2.7 | 0.36 – 0.90 |

Share of days with S_z ≥ 0.99, by asset: 0.6–1.7% for stocks and ETFs, 1.1% for ETH, 2.5% for BTC
and 3.4% for DOGE. Crypto is more often unusual even against a pooled baseline.

The COVID crash scoring as high as the GME rally is exactly why the limitations note exists:
Layer 1 measures *unusualness*, not intent.

**Why log range** (decision D20): (H − L)/C cannot be negative and has a long upper tail. A
symmetric median/MAD baseline then calls high ranges "extreme" about 4× as often as the other
signals (5.6% of days at z ≥ 3, against 1.3% for the log range). Volume is already scored in
logs for the same reason.

## Using it

```python
from app.manipulation.zscores import fit_reference, layer1

ref = fit_reference(snapshot.bars, until=cfg.splits.train_end)
table = layer1(bars, lookback=cfg.detector.lookback, reference=ref)
# → z_ret z_vol z_range z_ret5 z_star s_z   (one row per bar)
```
