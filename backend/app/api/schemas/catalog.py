"""Response schemas for assets and model versions (plan §18.2–18.3)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class AssetOut(BaseModel):
    symbol: str
    name: str | None
    asset_type: Literal["equity", "etf", "crypto", "index"]
    exchange: str | None
    currency: str | None
    # pool: the main models' universe; global: listed outside the US; index: tracking only
    group: Literal["pool", "global", "index"]
    first_date: date | None
    last_date: date | None
    bars: int


class ModelVersionOut(BaseModel):
    version: str
    model_type: Literal["logreg", "xgb"]
    calibration_method: Literal["sigmoid", "isotonic", "none"] | None
    horizon: int
    threshold_mode: str
    threshold_k: float | None
    is_active: bool
    is_reliable: bool
    data_snapshot_sha256: str
    created_at: datetime
    metrics: dict[str, dict[str, float]]  # split → metric → value


class ModelDetailOut(ModelVersionOut):
    feature_list: list[str]
    config: dict[str, Any]
    split_ranges: dict[str, Any]


class Curve(BaseModel):
    prob_pred: list[float]  # mean forecast probability per bin
    prob_true: list[float]  # observed frequency per bin


class BandMiss(BaseModel):
    class_: str = Field(alias="class")
    bin: int
    predicted: float
    lo: float
    hi: float


class ReliabilityCheck(BaseModel):
    """The reliability rule (docs/models.md) and how this model fared on each part."""

    reliable: bool
    max_ece: float
    ece: float | None
    ece_ok: bool
    beats_climatology: bool
    curves_in_bands: bool
    bins_checked: int | None
    misses: list[BandMiss]
    checked_on: str | None
    provisional: bool


class HoldoutMetrics(BaseModel):
    n: int
    log_loss: float
    brier: float
    ece: float
    classwise_ece: float | None = None
    accuracy: float
    balanced_accuracy: float | None = None
    macro_f1: float | None = None
    roc_auc_ovr: float | None = None
    log_loss_skill: float | None = None
    brier_skill: float | None = None
    class_freq: list[float] | None = None
    mean_prob: list[float] | None = None
    confusion_matrix: list[list[int]] | None = None  # rows: actual, columns: predicted


class CoveragePoint(BaseModel):
    threshold: float
    coverage: float
    rows: int
    accuracy: float | None = None
    log_loss: float | None = None


class EvaluationPeriod(BaseModel):
    rows: int
    start: date
    end: date


class FeatureShare(BaseModel):
    feature: str
    share: float  # of the total importance (shares sum to 1)


class FeatureImportance(BaseModel):
    method: Literal["total_gain", "mean_abs_coefficient"]
    source_version: str  # the uncalibrated base model it was measured on
    values: list[FeatureShare]


class ClimatologyScores(BaseModel):
    """Climatology (always forecasting the training base rates) on the same holdout rows,
    recovered exactly from the stored skill scores: reference = score / (1 − skill)."""

    log_loss: float | None
    brier: float | None


class ModelEvaluationOut(BaseModel):
    """What the model's own artifact records about its evaluation; nothing is recomputed."""

    version: str
    model_type: str
    calibration_method: str | None
    classes: list[str]
    horizon: int
    is_reliable: bool
    trained_on: str | None
    training_period: EvaluationPeriod | None
    calibration_fit: EvaluationPeriod | None
    calibration_holdout: EvaluationPeriod | None
    holdout_metrics: dict[str, HoldoutMetrics]  # calibration method ("none" = raw) → metrics
    cv_mean: dict[str, float] | None  # walk-forward CV on train + val, before calibration
    reliability: ReliabilityCheck | None
    curves: dict[str, dict[str, Curve]]  # "before" / "after" → class → curve
    abstention_share: float | None
    abstention_reasons: dict[str, float]  # reason → share of holdout rows
    coverage_curve: list[CoveragePoint]
    climatology_holdout: ClimatologyScores | None
    feature_importance: FeatureImportance | None
    test_metrics: dict[str, float] | None = None  # the one locked-test evaluation, once it ran
    test_evaluated_at: str | None = None
    climatology_test: ClimatologyScores | None = None
    data_snapshot_sha256: str
