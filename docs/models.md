# Direction models

Module C predicts, for every asset and day, the probabilities that the next 5 bars end UP, DOWN
or SIDEWAYS (labels are defined in [features.md](features.md)). This page covers the three
models, how they are trained and scored, how trained models are stored, and the first results.

| Part | Code | Tests |
|---|---|---|
| Models | `backend/app/prediction/models.py` | `test_models.py` |
| Training and comparison | `backend/app/prediction/training.py` | `test_models.py` |
| Metrics | `backend/app/prediction/calibration/metrics.py` | `test_metrics.py` |
| Saving and loading | `backend/app/prediction/artifacts.py` | `test_models.py` |
| Training script | `ml/training/train_baselines.py` | run it (below) |

```bash
backend/.venv/bin/python ml/training/train_baselines.py             # train, save, write report
backend/.venv/bin/python ml/training/train_baselines.py --no-save   # print the comparison only
```

The script takes a few seconds. It writes `ml/evaluation/baselines.md` (the comparison tables)
and one folder per model under `ml/artifacts/`.

## The three models (plan §11.1)

| Model | What it does | Why it is here |
|---|---|---|
| **Climatology** | Always predicts the training class frequencies (≈ 26% DOWN, 40% SIDEWAYS, 35% UP), with one pseudo-count per class so no probability is 0 | The bar to clear. A model that cannot beat "always predict the base rates" has learned nothing useful |
| **Logistic regression** | Standardizes each feature, then a multinomial logistic regression (L2 penalty, C = 1) | Simple, interpretable, usually well calibrated |
| **XGBoost** | Gradient-boosted decision trees with 3-class soft-max probabilities | The primary model: can capture non-linear effects and interactions |

All three are fitted on the **train** split only (2010–2018) and compared on the **validation**
split (2019–2020). The scaler in the logistic-regression pipeline is fitted inside the pipeline,
on training rows only. The calibration split is kept for Week 7, and the test split stays locked.

**XGBoost settings for the first fit:** depth 3, learning rate 0.05, minimum child weight 10,
80% row and column subsampling, L2 penalty 1. These are conservative values from the middle of
the plan's search space. Week 6 tunes them with walk-forward cross-validation.

**How many trees.** XGBoost adds trees until a held-out score stops improving (early stopping,
patience 50 rounds). The held-out rows are the **last 20% of the training period** (April 2017
to December 2018), separated from the rest by the usual purge and embargo, not the validation
split. Then the model is refitted on all training rows with the chosen number of trees. Using
the validation split would make its validation score look better than it is (decision D22).

## How forecasts are scored (plan §13.2)

| Metric | What it measures | Good value |
|---|---|---|
| **Log loss** | −mean ln(probability given to what actually happened). Punishes confident mistakes hard | Lower; ln 3 = 1.0986 for (⅓, ⅓, ⅓) |
| **Brier score** | Mean squared distance between the probability vector and the outcome | Lower; ⅔ for (⅓, ⅓, ⅓) |
| **Skill** (log loss, Brier) | 1 − score / climatology's score on the same rows | Above 0 = better than base rates |
| **ECE** | Average gap between the top probability and how often that class happened (15 bins) | Close to 0 = "60% means 60%" |
| Accuracy, balanced accuracy, macro-F1 | How often the most likely class was right (balanced: averaged per class) | Higher |
| ROC-AUC (one-vs-rest, macro) | How well the probabilities rank rows of each class above the others | 0.5 = chance |

Log loss is the main criterion, because the system acts on the probabilities themselves, not just
on which class is most likely. The formulas are written out by hand in `metrics.py` and checked
against hand-computed examples.

## First results (Week 5)

Validation split, 13,565 rows (from `ml/evaluation/baselines.md`, snapshot `db51056f…`):

| | Log loss | Log-loss skill | Brier | Brier skill | ECE | Accuracy | Balanced acc. | ROC-AUC |
|---|---|---|---|---|---|---|---|---|
| Climatology | 1.0712 | 0 | 0.6489 | 0 | 0.034 | 42.8% | 33.3% | 0.500 |
| Logistic regression | **1.0627** | **+0.79%** | **0.6370** | **+1.8%** | **0.016** | **45.2%** | **38.0%** | **0.582** |
| XGBoost (13 trees) | 1.0628 | +0.78% | 0.6424 | +1.0% | 0.061 | 43.6% | 34.2% | 0.569 |

What this says:

- **Both models beat the base rates, but only just.** That fits the exploratory analysis: day-to-day
  direction is close to unpredictable (EDA §3). Skill of about 1% in log loss is small, but it is
  measured honestly: out of sample, with purged splits. The plan's acceptance check for this
  phase ("XGBoost beats climatology on validation log loss") is met.
- **Logistic regression is as good as XGBoost here**, and better calibrated. Early stopping kept
  only 13 trees: on the 2017–18 holdout, extra trees stopped helping almost at once. This first
  XGBoost is therefore barely more than the base rates plus a volatility adjustment. Tuning in
  Week 6 (depth, learning rate, regularization, chosen on walk-forward folds) decides whether it
  can do better.
- **XGBoost is not yet well calibrated** (ECE 0.061, against 0.034 for climatology and 0.016
  for logistic regression). When it names a most likely class, the probability it gives and how
  often that class actually happens differ by about 6 points on average. Validation also has
  fewer DOWN weeks than training (23% vs. 26%), which every model trained on 2010–2018 inherits.
  Calibration on the separate calibration split (Week 7) is meant to fix this.
- **Results vary by period.** Logistic regression is clearly ahead in 2019 (log loss 1.037 vs.
  1.069 for climatology) but behind in 2020 (1.089 vs. 1.073), the COVID crash year. XGBoost is
  more stable (better than climatology in both years). Crypto is where both models gain most.
- **Volatility and market context matter most.** Both models rank 20-day volatility first.
  XGBoost then uses SPY's 5-day return and volatility, then ATR. Volume and price-volume features
  contribute little so far.

## Saved models (plan §11.5)

Each training run saves every model in its own folder:

```text
ml/artifacts/<model>/<model>-<YYYYMMDD>-<git short sha>/
    model.joblib      the fitted estimator (not in git)
    metadata.json     everything needed to reproduce and judge it (in git)
ml/artifacts/runs.csv one line per model per run, including models that are not kept (in git)
```

`metadata.json` records the version, git commit (marked `+dirty` if there were uncommitted
changes), library versions, snapshot hash, feature list, label and split settings, the actual
date range and row count of every split, model parameters, metrics on train and validation,
feature importance and, for XGBoost, the early-stopping details. A version is never
overwritten: a second run on the same day and commit gets `-2`, `-3`, and so on.

After saving, the script reloads each model and checks that it reproduces the validation
probabilities **bit for bit**. XGBoost runs single-threaded so that this also holds across runs
and machines (decision D23).

The database registry (`model_versions` table) and the active-model switch come with the API
work.
