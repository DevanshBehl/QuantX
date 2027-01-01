# Detector card: the Suspicious Activity Score

The anomaly detector scores every asset-day from 0 to 100 for statistically unusual price-volume
behaviour, explains each score, and turns high-scoring episodes into alerts. The plan asks for a
card with intended use, data, metrics and limitations (plan §22); the format follows model cards
(Mitchell et al., 2019).

| | |
|---|---|
| Version | `detector-1.0` |
| Inputs | Daily OHLCV of one asset, plus its own history (no other assets, no labels) |
| Output | SAS 0–100; category LOW (< 40), MODERATE (40–64), HIGH (65–84), CRITICAL (≥ 85); explanation; pattern label; evidence |
| Evaluation | 130 synthetic pump-and-dump events injected into real series; false-alert rate on the untouched real series |
| Code | `backend/app/manipulation/`, `ml/evaluation/detector_eval.py`; details in [detector.md](detector.md) |

## Intended use

- **For:** pointing a researcher at days whose price and volume behaved unusually *for that
  asset*, with the evidence needed to judge them, and as a veto in the decision engine
  (SAS ≥ 65 blocks a simulated trade, ≥ 40 halves its size).
- **Not for market indices or funds listed outside the US.** Indices have a separate price-only alert
  ([detector.md](detector.md#unusual-moves-in-market-indices)); the funds have none.
- **Not for:** accusing anyone of manipulation. A high score means "statistically unusual",
  never "manipulated". Every alert, page and API response carries that statement.

## How it scores

| Layer | Weight | What it measures |
|---|---|---|
| 1. Robust z-scores | 0.35 | Return, volume, range and 5-day return against the asset's previous 60 days (median and MAD, today excluded) |
| 2. Pattern rules R1–R6 | 0.35 | Sudden rise, volume spike, volatility expansion, rapid reversal, price-volume divergence, persistent abnormal volume |
| 3. Isolation Forest | 0.30 | How isolated the day is among the asset's trailing three years (fitted on earlier years only) |

Layers 1 and 3 pass through a tail mapping, so ordinary days score near 0. A missing layer's
weight is shared by the others. Days above MODERATE are merged into episodes, with one alert per
episode at its peak.

## Evaluation

There is no labelled dataset of daily-bar manipulation, so recall is measured on **injected**
events. Each one is a pump of +20% to +300% over 1–5 days on 3–20× volume, followed by a dump
that gives back 50–100% within 10 days, written into a copy of a real series (5 per asset). The
detector is fitted on real data only. False alerts are alert episodes on the untouched real
series, so they are an *upper bound*, because real data contains genuine events.

| Layers | Threshold | Recall | Median delay (bars) | Alerts per asset-year (real) |
|---|---|---|---|---|
| Combined | 40 | 1.00 | 0 | 2.67 |
| **Combined** | **65** | **0.94** | **0** | **0.47** |
| Combined | 85 | 0.54 | 2 | 0.02 |
| z-scores only | 65 | 0.98 | 0 | 1.89 |
| Rules only | 65 | 0.68 | 2 | 0.05 |
| Isolation Forest only | 65 | 0.98 | 0 | 1.73 |

**Objective O2 is met at the HIGH threshold:** recall 0.94 (target ≥ 0.80) at 0.47 alerts per
asset-year (target ≤ 1). No single layer manages both: z-scores and the forest alone alert about
four times as often, and rules alone miss a third of the events. Recall falls for the smallest
events: 0.82 at 65 for run-ups under 40%.

**On real data**, 97.6% of days are LOW, 2.0% MODERATE, 0.4% HIGH and 0.01% CRITICAL. The seven
CRITICAL episodes over 16 years are discussed in [case_studies.md](case_studies.md): four
retail-driven "meme" episodes (AMC and GameStop in January 2021, Dogecoin in January 2021,
GameStop in May 2024) and three driven by news (Alphabet's July 2015 earnings, the August 2011
US downgrade sell-off, Bitcoin's January 2017 reversal). None has a public finding of
manipulation.

## Limitations

- **OHLCV only.** It cannot see order-book or participant behaviour, so it cannot detect
  spoofing, layering or wash trading, and it cannot tell manipulation from news, earnings, index
  changes or retail enthusiasm. These all look the same in daily bars.
- **Synthetic recall.** The injected events follow one stylised shape. Real schemes can be slower,
  smaller or spread over assets, and recall on those is unknown.
- **No ground truth on real data.** The false-alert rate counts genuine events as false alerts,
  so it is pessimistic; and there is no measured precision on real data.
- **Per-asset baselines.** A volatile asset needs a bigger move to score high, and an asset with a
  short history has no Isolation Forest score for its first years.
- **The weights were not tuned on the evaluation events** (a rules-heavy mix would alert less);
  choosing them from the evaluation would have overfit it.

## Ethical considerations

Alert wording never names manipulation or people; the limitations text is attached to every
alert; synthetic events exist only inside evaluation code and are never stored with real data;
case studies cite public sources only.
