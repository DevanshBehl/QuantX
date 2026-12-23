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
| Tuning | `backend/app/prediction/tuning.py` | `test_tuning_registry.py` |
| Registry | `backend/app/prediction/registry.py` | `test_tuning_registry.py` |
| Training scripts | `ml/training/train_baselines.py`, `ml/training/tune_models.py` | run them (below) |

```bash
backend/.venv/bin/python ml/training/tune_models.py                 # tune, fit, save, register (~5 min)
backend/.venv/bin/python ml/training/tune_models.py --trials 5      # quick run
backend/.venv/bin/python ml/training/train_baselines.py             # Week 5 untuned first fit
```

`tune_models.py` produces the current models. It writes `ml/evaluation/tuning.md` (the
comparison tables), `ml/evaluation/tuning_trials.csv` (every trial), one folder per model under
`ml/artifacts/`, and registry rows in the database. `train_baselines.py` is kept as the untuned
reference and writes `ml/evaluation/baselines.md`.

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

## Tuning (Week 6)

**How.** Walk-forward cross-validation on the train and validation periods together (2010–2020,
65,231 rows), as plan §11.2 asks. The period is cut into 5 date blocks. Fold *i* trains on
blocks 1…*i* and is scored on block *i* + 1, with purge and embargo at each boundary:

| Fold | Trains on | Scored on | Rows (train / scored) |
|---|---|---|---|
| 1 | 2010 – May 2012 | Jun 2012 – Jul 2014 | 11,692 / 11,854 |
| 2 | 2010 – Jul 2014 | Jul 2014 – Sep 2016 | 23,629 / 12,990 |
| 3 | 2010 – Sep 2016 | Sep 2016 – Nov 2018 | 36,729 / 13,748 |
| 4 | 2010 – Oct 2018 | Nov 2018 – Dec 2020 | 50,589 / 14,376 |

Every candidate is scored on the same four folds, and the score is the mean log loss.

- **XGBoost**: 50 settings from a seeded random search over the plan's ranges (decision D24).
  Inside each fold, the number of trees is chosen by early stopping on the end of the fold's own
  training data.
- **Logistic regression**: 13 values of C from 10⁻⁵ to 10 (D25).

The calibration and test splits are not read. After tuning, the two winners and climatology are
refitted on all of 2010–2020 (D26).

**Results** (mean over the four scored blocks, from `ml/evaluation/tuning.md`):

| | Log loss | Log-loss skill | Brier skill | ECE | Accuracy | Balanced acc. | ROC-AUC |
|---|---|---|---|---|---|---|---|
| Climatology | 1.0802 | 0 | 0 | 0.017 | 40.6% | 33.3% | 0.500 |
| Logistic regression, C = 3·10⁻⁴ | **1.0716** | **+0.79%** | **+1.0%** | 0.022 | **42.4%** | **36.6%** | **0.555** |
| XGBoost, best of 50 | 1.0775 | +0.25% | +0.5% | 0.019 | 41.5% | 36.1% | 0.542 |

| Log loss per fold | Climatology | Logistic regression | XGBoost |
|---|---|---|---|
| 1 (2012–14) | 1.0801 | 1.0768 | 1.0895 |
| 2 (2014–16) | 1.0853 | 1.0744 | 1.0751 |
| 3 (2016–18) | 1.0800 | 1.0738 | 1.0797 |
| 4 (2018–20) | 1.0753 | 1.0614 | 1.0658 |

What this says:

- **Logistic regression is the better model on this data.** It beats climatology in all four
  periods. XGBoost beats it in three, is worse in fold 1, and is behind logistic regression in
  every fold.
- **Tuning barely matters for XGBoost.** The ten best settings score within about 0.001 of each other
  (1.0775–1.0787), and the Week 5 default is only 0.004 worse. When most parameter choices give
  the same score, the limit is the information in the features, not the model's settings.
- **Strong regularization wins.** The best logistic regression uses C ≈ 3·10⁻⁴: coefficients
  are pulled hard towards zero, so the model only moves a little away from the base rates. The
  best XGBoost settings use subsampling (60–65% of rows, 55–60% of features per tree) and stop at
  50–100 trees.
- **The edge is small, but out of sample and consistent.** About 0.8% better log loss than base
  rates, with ROC-AUC 0.555. Whether that is worth anything after costs is the backtest's
  question (Weeks 9–10). Calibration (Week 7) comes first.
- **Same features matter as in Week 5:** 20-day volatility, SPY's volatility and 5-day return,
  and ATR lead in both models.

The final models trained on 2010–2020 are `logreg-<date>-<sha>` (C = 3·10⁻⁴) and
`xgb-<date>-<sha>` (trial 48's settings, 60 trees after early stopping on mid-2018 to 2020).
Exact versions are in `ml/evaluation/tuning.md`.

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

## Registry

`registry.register` adds a saved logistic-regression or XGBoost artifact to the `model_versions`
table: version, type, label settings, feature list, parameters, snapshot hash, split ranges and
the artifact's path. Its CV metrics go to `model_metrics` (split `val`, scheme
`walk_forward_cv`). Climatology is a reference, not a servable model, so it is not registered.

Every new version starts **inactive** and **not reliable**:

- `activate(version)` makes one version the one the API serves; all others become inactive.
- `is_reliable` is set only after calibration (Week 7) passes the reliability rule (plan §13.2).
  Until then the decision engine must treat predictions as unreliable and answer NO TRADE.

`tune_models.py` registers its two models without activating either: which one to serve is
decided after calibration.

## Calibration and abstention (Week 7)

Code: `app/prediction/calibration/{calibrate,abstention}.py`; script
`ml/training/calibrate_models.py`; report [ml/evaluation/calibration.md](../ml/evaluation/calibration.md).

**How.** The calibration split (2021-01-01 – 2022-06-30) is cut in two, purged and embargoed:
calibrators are fitted on the first 75% (2021-01 – 2022-02, 7,415 rows) and the three options,
`none`, `sigmoid` and `isotonic`, are compared on the last 25% (2022-02 – 2022-06, 2,362 rows).
The tuned model is frozen (`FrozenEstimator`); only the calibrator learns. The lowest held-out
log loss wins (D33). Each calibrated model is saved as a new version and registered (D32).

| Model (held-out quarter) | Method | Log loss | Skill vs. climatology | ECE |
|---|---|---|---|---|
| Logistic regression | none | 1.1067 | +0.67% | 0.080 |
| Logistic regression | **sigmoid** | **1.1018** | **+1.11%** | **0.064** |
| Logistic regression | isotonic | 1.1128 | +0.12% | 0.094 |
| XGBoost | none | 1.1041 | +0.90% | 0.060 |
| XGBoost | **sigmoid** | **1.1038** | **+0.93%** | 0.070 |
| XGBoost | isotonic | 1.1387 | −2.2% | 0.078 |

**Reliability rule** (plan §13.1): ECE ≤ 0.05, log loss below climatology, and reliability
curves inside 95% bootstrap bands. Both models beat climatology, but **neither passes**: ECE
is 0.064 / 0.070, and the curves miss their bands. The main cause is a shift in class balance:
2022's bear market had 35% DOWN labels against ~25–28% predicted, which a calibrator fitted on
2021 cannot know. Both versions are therefore registered with `is_reliable = false`; the
logistic regression (lower log loss) is the active version. Until a model is reliable the
decision engine will answer NO TRADE (`MODEL_UNRELIABLE`), as the plan intends.

**Abstention** (plan §14.3): a forecast is withheld when any check fails.

| Reason | Rule (`config/default.yaml → abstention`) |
|---|---|
| LOW_CONFIDENCE | highest probability < 0.45 |
| LOW_MARGIN | highest − second < 0.10 |
| HIGH_ENTROPY | entropy / log 3 > 0.95 |
| INSUFFICIENT_HISTORY | fewer than 252 earlier bars for the asset |
| DATA_QUALITY | the row's data-quality flag is set |
| FEATURE_OUT_OF_RANGE | a feature outside its 0.1–99.9% range on train + val (stored in metadata) |
| MODEL_UNRELIABLE | the model version is not reliable |

On the held-out quarter the probability checks alone withhold 95% of logistic-regression
forecasts and 77% of XGBoost's: direction is barely predictable, and the thresholds say so. The
coverage curve shows the trade-off honestly. Logistic-regression forecasts with a highest
probability ≥ 0.45 (18% of rows) are right 56% of the time, against 38% overall.

## Walk-forward predictions (Week 10)

For backtests, the active model's recipe is refitted once a year on an expanding window,
calibrated on the year before the one it predicts, and used to predict that year
(`ml/training/walk_forward.py`; details in [backtesting.md](backtesting.md#walk-forward-predictions-plan-162-week-10)).
On the development folds (2016–2022) the holdout skill over climatology is −2.1% to 2.7% and
the ECE 0.02–0.08; no fold passes the reliability rule ([folds](../ml/evaluation/walk_forward.md)).

## Reproducing a model (objective O8)

`scripts/reproduce.py` rebuilds a registered model from scratch: it finds the data snapshot by
the hash the model recorded, refuses if the configured labels or splits have changed, refits the
base model on the same train + validation rows with the recorded parameters and seed, and
recalibrates it exactly as `ml/training/calibrate_models.py` did. Both the logistic regression
and the XGBoost model reproduce **bit for bit**: identical probabilities on every row, identical
calibration-holdout metrics for every method, the same chosen method and reliability verdict.

## The final evaluation on the locked test split (Week 13)

`ml/evaluation/evaluate_final.py` is the only code that reads the test split
(`select(..., confirm_final=True)`), and it reads it once:

1. A dry run (no flag) prints the pre-registration: every model, threshold, cost, risk setting
   and the walk-forward run that will be evaluated. Nothing is read from the test split.
2. `--confirm` writes that record and a lock file to `ml/evaluation/final/` **before** reading
   any test row, then scores every calibrated model and the walk-forward forecasts on the test
   rows against climatology (objective O3), backtests the test period, and compares the
   detector's alert rate with the development period.
3. A second run is refused. `--acknowledge-rerun` overrides this, and the lock file keeps a
   record of every run, so a repeated evaluation is visible rather than hidden (D56).

