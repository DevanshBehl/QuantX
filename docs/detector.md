# Anomaly detector

Module B flags days whose price and volume behaviour is statistically unusual. It is built in
three layers that are combined into a Suspicious Activity Score from 0 to 100 (plan §12):

| Layer | What it looks at | Status |
|---|---|---|
| 1 · z-scores | How far today's return, volume, range and 5-day return are from the asset's own recent normal | **Built (Week 5)** |
| 2 · Pattern rules | Pump-and-dump shapes: sudden rise, volume spike, volatility expansion, reversal | **Built (Week 6)** |
| 3 · Isolation Forest | Unusual *combinations* of signals, learned across all assets | **Built (Week 6)** |
| Synthetic injector | Writes known pump-and-dump events into real series, to measure the detector | **Built (Week 6)** |
| Score | Weighted combination of the three, categories, explanations, evaluation on synthetic events | Week 7 |

> **What this cannot do.** The detector sees only daily open, high, low, close and volume.
> Genuine news (earnings, mergers, index changes, market crashes, retail enthusiasm) produces
> the same patterns as manipulation. An alert is a statistical signal, **not evidence of
> manipulation**. Spoofing, layering and wash trading cannot be detected from this data.

| Part | Code | Tests |
|---|---|---|
| Layer 1 | `backend/app/manipulation/zscores.py` | `test_zscores.py` |
| Layer 2 | `backend/app/manipulation/rules.py` | `test_rules.py` |
| Layer 3 | `backend/app/manipulation/isolation_forest.py` | `test_isolation_synthetic.py` |
| Synthetic events | `backend/app/manipulation/synthetic.py` | `test_isolation_synthetic.py` |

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

## Layer 2: pattern rules

Six rules look for the shapes of a pump-and-dump in daily bars (plan §12.2, after Kamps &
Kleinberg 2018 and Xu & Livshits 2019). σ60 is the standard deviation of the previous 60 daily
log returns; "previous" always excludes today.

| Rule | Fires on day *t* when | Weight in S_r |
|---|---|---|
| R1 sudden rise | the close rose ≥ 15% **and** ≥ 3·σ60·√k over the last k = 1…5 days (log returns) | 0.20 |
| R2 volume spike | volume ≥ 3 × the median volume of the previous 60 days | 0.20 |
| R3 volatility expansion | 10-day volatility ≥ 2 × 60-day volatility | 0.15 |
| R4 rapid reversal | a run-up that fired R1 within the last 10 days has given back ≥ 50% of its gain | 0.25 |
| R5 price-volume divergence | heavy volume (≥ 3×) with almost no price move (< 0.5·σ60), or a large move (robust z ≥ 3) on below-normal volume | 0.10 |
| R6 persistence | robust volume z ≥ 2 on at least 3 of the last 5 days | 0.10 |

**R4 in detail.** For a run-up that fired R1 on day *s*, the *base* is the lowest close of the
5 days before *s*, and the *peak* is the highest close from *s* up to today. R4 fires on day *t*
(at most 10 days after *s*) when (peak − close) ≥ 50% of (peak − base). It only uses closes up
to *t*, so it is known on the day it fires.

**Pattern labels**

| Label | Condition | Put on |
|---|---|---|
| `PUMP_PHASE_SUSPECTED` | R1, R2 and R3 on the same day | that day |
| `PUMP_AND_DUMP_PATTERN` | R4, for a run-up that also had a volume spike (R2) on its R1 day or the 4 days before | the day the reversal is seen |

The full pattern can only be known once the dump has happened, so it is reported on that day:
**no future data is used**. A test confirms that the label never appears before the peak.

**S_r** = sum of the weights of the rules that fired (0 to 1).

## Layer 3: Isolation Forest

An Isolation Forest (Liu, Ting & Zhou 2008) splits the data at random. Rows that can be
separated from the rest in a few splits are unusual. Unlike Layers 1 and 2, it judges
*combinations*: a large range and heavy volume on a day the price hardly moved can be rare even
if no single number is extreme.

- **Inputs** (9 per day): z_ret, z_vol, z_range, z_ret5, vol_ratio_20, vol_ratio_10_60,
  hl_range, pv_corr_20, gap.
- **Fitted on the past only.** One forest is fitted on all assets pooled, using the 3 years
  before each calendar year, and then scores that year (`score_by_year`). 300 trees, 256 rows
  per tree, seeded.
- **S_if** = the percentile of the day's anomaly score among the forest's own training rows.

The data starts in 2010, so the forests for 2011–2012 learn from less than 3 years. 2010 itself
has nothing before it and is not scored (decision D28).

## Synthetic pump-and-dump events

There is no labelled dataset of daily-bar stock manipulation, so the detector is measured on
**injected** events (plan §12.4). `synthetic.inject` writes a pump-and-dump with known
parameters into a real series:

1. **Pump**: over 1–5 days the close rises by 20–300% in equal daily steps, with volume
   multiplied by 3–20.
2. **Dump**: over the next 1–10 days it gives back 50–100% of the gain, with volume still raised
   (√ of the multiplier).
3. **After**: the rest of the series continues from the new level, without a jump.

Earlier bars are untouched, and every bar stays valid (high ≥ open, close ≥ low).
`make_events` creates several copies of every asset, each with one event at a random date and
random parameters from those ranges (seeded).

Synthetic series are named `SYN_<symbol>_<n>` and every event is recorded with
`label_source = "synthetic"`. They exist only inside tests and evaluation scripts, and are
never stored with real data or presented as real manipulation.

## On real data (Layers 2 and 3)

Snapshot `2026-12-18`, all 26 assets:

| | Share of days |
|---|---|
| R1 sudden rise | 0.44% |
| R2 volume spike | 1.9% |
| R3 volatility expansion | 0.95% |
| R4 rapid reversal | 0.36% |
| R5 price-volume divergence | 0.37% |
| R6 persistent volume | 3.8% |
| S_if ≥ 0.99 (2013 onwards) | 1.2% |

**GME, January 2021.** R1, R2 and R6 fire from 22 January. On 28–29 January R3 joins them, and
the day is labelled `PUMP_PHASE_SUSPECTED`. On 2 February, after the price fell about 90% of
the way back from a run-up of about +400%, R4 fires and the day is labelled
`PUMP_AND_DUMP_PATTERN`. The Isolation Forest puts 22–29 January at the 99.9th–100th percentile.
The most unusual days of all for the forest are GME and AMC on 13–14 May 2024, the second
meme-stock rally.

**The rules also fire on genuine events.** `PUMP_AND_DUMP_PATTERN` days per asset-year: DOGE
9.3, AMC 4.0, BTC 2.9, GME 2.0, TSLA 1.3, BAC and NVDA 0.9. For BAC this is mostly the 2020
crash and rebound. These are *days*, and one episode usually spans several of them. Week 7
counts alerts per episode and measures the false-alert rate properly.

**Injected events.** Across 52 injected events (2 per asset), R1 fired during 98% of them, R2
during all of them, `PUMP_AND_DUMP_PATTERN` on 92% and `PUMP_PHASE_SUSPECTED` on 69%. These are
first checks; the full evaluation (precision, recall, detection delay, false alerts per
asset-year, and z-only / rules-only / forest-only ablations) comes with the combined score in
Week 7.

## Using it

```python
from app.manipulation.isolation_forest import score_by_year
from app.manipulation.rules import rules
from app.manipulation.zscores import fit_reference, layer1

ref = fit_reference(snapshot.bars, until=cfg.splits.train_end)
z = layer1(bars, lookback=cfg.detector.lookback, reference=ref)
# → z_ret z_vol z_range z_ret5 z_star s_z
r = rules(bars, lookback=cfg.detector.lookback)
# → R1 … R6, s_r, pattern, vol_ratio, sigma60, run_up_pct, reversal_pct
s_if = score_by_year(pooled_frame, window_years=cfg.detector.iforest_window_years)
# pooled_frame: all assets' features + z-scores with a date column → if_score, s_if, if_fit_end
```

## Suspicious Activity Score (Week 7)

Code: `app/manipulation/scoring.py` (score, categories, episodes), `app/manipulation/explain.py`
(alert payload and explanation).

    SAS = 100 · clip(0.35 · T(S_z) + 0.35 · S_r + 0.30 · T(S_if), 0, 1),
    T(p) = clip(−log10(1 − p) / 3, 0, 1)

The tail mapping T (D29) keeps ordinary days near zero: a median day scores ~7. Without S_if the
other two weights are rescaled (D30).

| Category | SAS | Share of real days |
|---|---|---|
| LOW | 0–39 | 97.6% |
| MODERATE | 40–64 | 2.0% |
| HIGH | 65–84 | 0.37% |
| CRITICAL | 85–100 | 0.01% |

Each alert names its pattern (pump-and-dump, pump phase, volume anomaly, price–volume
divergence), the indicators, the rules fired, a plain explanation, and the same limitations
note: an alert is a statistical anomaly, not evidence of manipulation.

```python
from app.manipulation.scoring import Detector, episodes
from app.manipulation.explain import make_alert

det = Detector.fit(snapshot.bars, cfg)      # Layer 1 reference to 2018, yearly forests
table = det.score_all(snapshot.bars)        # every layer + sas, category, pattern_label
alert = make_alert("GME", table.iloc[i])    # plan §18.3 payload
```

## Evaluation (Week 7)

Script `ml/evaluation/detector_eval.py`; report
[ml/evaluation/detector_eval.md](../ml/evaluation/detector_eval.md), per-event results in
`detector_events.csv`. 130 pump-and-dump events (5 per asset) are injected into copies of real
series and only scored. The detector is fitted on real data only. False alerts are alert
*episodes* (D31) on the untouched real series. Real data contains genuine events (GME and AMC
2021, DOGE, crypto crashes), so this rate is an upper bound.

| Layers | Threshold | Recall | Alerts / asset-year (real) |
|---|---|---|---|
| combined | 40 | 1.00 | 2.67 |
| **combined** | **65** | **0.94** | **0.47** |
| combined | 85 | 0.54 | 0.02 |
| z-scores only | 65 | 0.98 | 1.89 |
| rules only | 65 | 0.68 | 0.05 |
| forest only | 65 | 0.98 | 1.73 |

**Objective O2 is met at the HIGH threshold:** recall 0.94 (≥ 0.80) at 0.47 alerts per
asset-year (≤ 1). No single layer manages both: z-scores and the forest alert too often alone,
and rules alone miss a third of the events. Detection is immediate (median delay 0 bars at 65).
The pump-and-dump label itself waits for the reversal, by design.

**Weights (D21).** Shifting weight towards the rules lowers false alerts (0.22 / asset-year)
at slightly lower recall (0.91). Shifting it towards z-scores or the forest does the opposite.
The defaults sit between these. The rules-heavy weighting is a reasonable alternative, but
choosing it from this table would tune on the evaluation events, so the defaults stay.

**Real CRITICAL episodes** (seven over 16 years) include AMC and GME in January–February 2021,
GME in May 2024, and DOGE in January 2021 (the documented meme events). The rest are GOOGL's
July 2015 earnings jump, BAC in August 2011 and BTC in January 2017: genuine news, which is
exactly why every alert carries the limitations note.

## Unusual moves in market indices

Code: `app/manipulation/index_moves.py`, `app/services/index_alerts.py`; tests: `test_indices.py`.

Indices do not get a Suspicious Activity Score. Its rules look for pump-and-dump shapes (R1 needs a
15% rise within five days) and volume spikes, while Yahoo's index volume is often missing. They get
a simpler, separate measure from prices only. It reuses Layer 1 without volume: z* is the most
extreme of |z_ret|, |z_ret5| and the upward side of z_range. The cut-offs are percentiles of z* over
all stored indices up to the end of the training split (17,517 index-days):

| Level | Percentile | z* |
|---|---|---|
| UNUSUAL | 99th | 4.65 |
| EXTREME | 99.9th | 7.86 |

Neighbouring days are merged into episodes as above, and the alert is dated at the most extreme day.

**Check on real data** (8 indices, 2010 to 2026). Ten well-known shocks were listed before looking at
the output, including the 2011 US downgrade, August 2015, Brexit, COVID, the June 2024 Indian
election result and the April 2025 tariffs. All 33 index-event pairs fall inside an alert, 22 of them
EXTREME. There are about 1.2 to 1.6 alerts per index per year.

**Limits.** These shocks are the largest moves of the period, so finding them is a sanity check, not a
measured recall. Days up to 2018 are compared with a reference that contains them. Since 2019 moves
have been more extreme than the reference: 1.6% of days pass the 99% level and 0.43% the 99.9% level.
Adding an index to the config shifts the cut-offs slightly.
