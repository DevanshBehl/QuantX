# Model card: QUANTX direction model

The model that estimates, for one asset and one trading day, the probabilities that the price is
UP, SIDEWAYS or DOWN five trading days later. Format after Mitchell et al. (2019), adapted to the
plan's requirements (plan §22: intended use, data, metrics, limitations).

| | |
|---|---|
| Active version | `logreg-20261222-9807d7a-sigmoid` (logistic regression, sigmoid calibration) |
| Compared against | `xgb-20261222-9807d7a-sigmoid` (XGBoost, sigmoid calibration) and climatology (the class base rates) |
| Reliability state | **Unreliable**: fails the reliability rule on the calibration holdout and on the test split, so every decision it feeds is NO TRADE |
| Data | Snapshot `db51056f…` (2026-12-18): 26 assets, daily bars from 2010 |
| Reproducible | Yes, bit for bit: `scripts/reproduce.py` (identical probabilities and metrics) |
| Code | `backend/app/prediction/`, `ml/training/`; details in [models.md](models.md) |

## Intended use

- **For:** research and teaching. It shows how a probabilistic forecast is built, calibrated,
  judged for reliability and *refused* when it is not good enough.
- **Not for:** investment decisions, live trading, or any statement about a real security's future
  price. The decision engine treats its output as unusable while it is unreliable, and the
  dashboard labels every probability as a model estimate.

## What it predicts

The label for day *t* compares the close five trading days later with the close on *t*:
UP if the log return exceeds τ, DOWN if it is below −τ, SIDEWAYS otherwise, with
τ = 0.5 · σ20 · √5 (σ20: the asset's 20-day volatility, known on day *t*). Scaling by volatility
keeps the three classes roughly balanced across calm and volatile assets
([features.md](features.md)).

## Inputs

32 scale-free features computed only from data available at the close of day *t* (moving-average
ratios, RSI, MACD, momentum, Bollinger position and width, ATR %, historical volatility, returns,
range, gaps, volume ratios and z-scores, price-volume correlation, and SPY's return and volatility
as market context). No-look-ahead tests cover every feature and the labels.

## Training and selection

| Step | Data | Rows |
|---|---|---|
| Fit and tune (walk-forward CV, 4 folds; 50 XGBoost trials, 13 values of C) | train + validation, 2010 – 2020 | 65,231 |
| Calibrate (sigmoid vs isotonic vs none, first 75%) | calibration, 2021-01 – 2022-02 | 7,415 |
| Judge reliability (last 25%, purged and embargoed) | calibration holdout, 2022-02 – 2022-06 | 2,362 |
| Final evaluation, once | locked test, 2022-07 onwards | see below |

Splits are by date across all assets, with a purge and a 5-day embargo between them. The chosen
logistic regression has C = 0.000316 (strong regularization); XGBoost uses 60 trees.

## Metrics

**Walk-forward cross-validation on train + validation** (mean of 4 folds, before calibration):

| | Log loss | Skill vs climatology | Brier | ECE | Accuracy | ROC-AUC |
|---|---|---|---|---|---|---|
| Climatology | 1.0802 | 0 | 0.6547 | 0.017 | 0.406 | 0.500 |
| Logistic regression | **1.0716** | **0.0079** | **0.6479** | 0.022 | **0.424** | **0.555** |
| XGBoost | 1.0775 | 0.0025 | 0.6517 | 0.019 | 0.415 | 0.542 |

**Calibration holdout** (2022-02 – 2022-06, after calibration):

| | Log loss | Skill vs climatology | ECE | Accuracy |
|---|---|---|---|---|
| Logistic regression, sigmoid | 1.1018 | 0.0111 | 0.064 | 0.377 |
| XGBoost, sigmoid | 1.1038 | 0.0093 | 0.070 | 0.382 |

**Locked test split** (30,433 asset-days, July 2022 – December 2026; evaluated once, on
23 December 2026, after pre-registration; [full report](../ml/evaluation/final/final_evaluation.md)):

| | Log loss | Skill vs climatology | ECE | Accuracy | Reliable on test |
|---|---|---|---|---|---|
| Climatology | 1.0879 | 0 | 0.000 | 0.402 | |
| Logistic regression, sigmoid (active) | 1.0765 | 0.0105 | 0.026 | 0.416 | no (curves outside bands) |
| XGBoost, sigmoid | **1.0735** | **0.0132** | **0.013** | **0.418** | no (curves outside bands) |

Objective O3 (XGBoost beats logistic regression and climatology, ECE ≤ 0.05) is **met** on the
test split. The active model was not changed afterwards: choosing XGBoost now would be selecting
on the test set.

## The reliability rule, and why the model fails it

A model may drive decisions only if, on held-out data, (1) its expected calibration error is at
most 0.05, (2) its log loss beats climatology, and (3) every well-populated bin of each class's
reliability curve lies inside a bootstrap 95% band. On the calibration holdout:

| Check | Result |
|---|---|
| ECE ≤ 0.05 | **fail** (0.064) |
| Beats climatology | pass (skill 0.011) |
| Curves inside bands | **fail** (5 of 7 checked bins outside) |

The skill over always forecasting the base rates is about 1% of log loss: real, but small. Most
of the calibration error comes from a regime change. The model forecast DOWN with an average
probability of 25%, but in the first half of 2022, a falling market, DOWN happened 35% of the
time. A model fitted on 2010–2020 did not expect that. The abstention rules agree. Even ignoring
reliability, 95% of holdout rows have probabilities too even to act on, and accuracy rises only on
the few confident rows: 0.56 on the 18% of rows whose top probability is at least 0.45.

## Ethical considerations and risks

- **Over-reliance:** a probability looks precise. Every view shows the reliability state, the
  abstention reasons and the statement that a probability is not a confidence level or accuracy.
- **Financial harm:** decisions are simulated; no broker or order routing exists in the code.
- **Selection bias:** about 28 model, calibration and threshold configurations were compared
  during development; the deflated Sharpe ratio in every backtest accounts for them.

## Limitations

- **Small edge.** Skill over climatology is about 1% of log loss in cross-validation and on the
  holdout. After trading costs this is not exploitable: backtests of the forecasts with the gate
  switched off lose money against buy-and-hold ([backtesting.md](backtesting.md)).
- **Non-stationarity.** Class frequencies drift with market regimes, and calibration fitted on one
  period degrades in the next (2022 shows this).
- **Universe.** 26 large or well-known assets chosen today, so there is survivorship bias. Crypto
  has less history (ETH and DOGE from late 2017).
- **Daily OHLCV only.** No fundamentals, news, order-book or intraday data.
- **One horizon.** Five trading days; other horizons were not trained.
- **US listings and crypto only.** The API refuses to apply this model to assets listed elsewhere.

## Related: the experimental fund model

`global_funds-20270101-ef88680-none` is a separate model for seven index funds listed outside the US. It
is not in the registry and cannot drive decisions.

| | |
|---|---|
| Model | Logistic regression with this model's settings (C = 0.000316), trained on the 26 main assets + 7 funds, 2010 – 2020; uncalibrated, because calibration made it worse |
| Market context | The last SPY session *before* the fund's date, because these markets close before New York |
| Cross-validation, fund rows | Skill 0.0077 over the funds' base rates |
| Calibration holdout, 604 fund rows | Skill −0.0047, ECE 0.086, 7 of 10 bins outside their bands |
| Reliability state | **Unreliable**: fails all three checks |
| Locked test split | Not read |

Full results: [global_funds.md](../ml/evaluation/global_funds.md); decisions D63 to D65.
