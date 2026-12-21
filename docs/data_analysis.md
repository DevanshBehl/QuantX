# What the data shows

A summary of the exploratory analysis in
[`ml/notebooks/01_eda.ipynb`](../ml/notebooks/01_eda.ipynb), which has the charts and the code.
The analysis reads snapshot `2026-12-18` (`snapshot_sha256` `db51056f…`), so the numbers below
can be reproduced exactly.

Each finding is followed by what it means for the system.

## 1. The dataset is complete and clean

108,126 daily bars for 26 assets. Stocks and ETFs cover 2010–2026; crypto starts at its Yahoo
listing (BTC 2014, ETH and DOGE 2017). There are no zero-volume days, no gaps longer than 5
trading days, and no bars rejected for bad values.

The only flags are 15 extreme one-day moves (|log return| > 0.5), all in GME and AMC, during
the meme-stock rallies of January–February 2021 and May–June 2024. They are real events and
they stay in the data.

## 2. Returns have fat tails

| | Excess kurtosis | 4σ days vs. normal |
|---|---|---|
| Large caps and ETFs | 4–25 | 65–122× as frequent |
| GME, AMC, DOGE | 66–99 | 100–137× as frequent |

A normal (bell-curve) distribution has excess kurtosis 0. Real returns have far more extreme
days than the bell curve allows.

**Meaning:** statistics built on mean and standard deviation are dominated by a few extreme
days. The anomaly detector therefore uses robust measures (median, median absolute deviation),
and thresholds come from observed quantiles, not normal-distribution tables.

## 3. Direction is barely predictable; the size of moves is

- Correlation between yesterday's and today's return (lag-1 autocorrelation) averages **−0.045**
  across the assets (SPY −0.10). That is close to zero, with a slight tendency to reverse.
- The same measure for the *size* of the move, |return|, averages **0.25** at lag 1 and stays
  near **0.16** over 20 days. Big moves follow big moves (*volatility clustering*).

**Meaning:** a model can expect only modest skill at predicting direction. Honest probabilities
(calibration) and the option to say "not sure" (abstention) are therefore central to the
design. Volatility-based features should carry real information.

## 4. A normal move differs six-fold between assets

One standard deviation of a 5-day move over the last year: about 2% for DIA and SPY, 3–5% for
most large caps, 5–7% for BTC, ETH, TSLA and NVDA, and 12% for INTC and AMC. Volatility also
changes over time within each asset.

**Meaning:** a fixed "±1% = UP/DOWN" rule would call nearly every week of a volatile stock a
trend and most weeks of SPY noise. The labels therefore use a **volatility-scaled** threshold,
and the features are scale-free, so one model can serve every asset.

## 5. Volume spikes: rare for large caps, common for meme assets

Days with volume above 3× the previous 20-day average: 0.2–1.4% of days for large caps, about
3% for GME, AMC and DOGE. Peaks reach 17–38× (AMC, DOGE).

**Meaning:** "unusual volume" must be judged against each asset's own robust baseline.

## 6. Market context: strong for stocks, weak for meme stocks and crypto

Correlation of daily returns with SPY (2018 on): 0.87–0.94 for the other ETFs, 0.39–0.76 for
large caps, 0.22–0.35 for crypto, about 0.2 for GME and AMC.

**Meaning:** SPY-based context features should help for regular stocks. Meme stocks and crypto
mostly follow their own news.

## 7. Indicators are verified on real prices

The in-house RSI, MACD, Bollinger Bands and ATR agree with the `ta` library to within
5.4 × 10⁻¹⁰ on all 26 assets (see [indicators.md](indicators.md)).

## 8. Crypto and stock calendars differ

31% of crypto bars fall on days with no SPY bar (weekends and US holidays).

**Meaning:** feature engineering needs a rule for market context on those days. The
recommended rule is to use the latest SPY values already known on that date (an "as-of" join
looking backwards). It never uses future data and keeps every crypto row. A 5-bar horizon also
means 5 calendar days for crypto but about 7 for stocks. Both were settled in Week 4: the as-of
join was adopted (D15) and the horizon counts bars (D16); see [decisions.md](decisions.md).
