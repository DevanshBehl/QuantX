"""Settings (environment) and the typed YAML configuration (config/default.yaml)."""

from __future__ import annotations

import re
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG_PATH = REPO_ROOT / "config" / "default.yaml"
DEFAULT_DB_PATH = REPO_ROOT / "data" / "quantx.db"
DEFAULT_SNAPSHOT_DIR = REPO_ROOT / "ml" / "datasets" / "snapshots"
DEFAULT_ARTIFACT_DIR = REPO_ROOT / "ml" / "artifacts"
DEFAULT_DIARY_DIR = REPO_ROOT / "data" / "diary"


class Settings(BaseSettings):
    """Process-level settings read from the environment (or a .env file)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    quantx_db_path: Path = DEFAULT_DB_PATH
    quantx_config: Path = DEFAULT_CONFIG_PATH
    quantx_snapshot_dir: Path = DEFAULT_SNAPSHOT_DIR
    quantx_artifact_dir: Path = DEFAULT_ARTIFACT_DIR
    quantx_diary_dir: Path = DEFAULT_DIARY_DIR
    quantx_log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class DataConfig(_Section):
    provider: Literal["yfinance", "csv"] = "yfinance"
    start: date
    end: date | None = None
    interval: Literal["1d"] = "1d"
    auto_adjust: bool = True
    max_gap_days: int = Field(5, ge=1)

    @model_validator(mode="after")
    def _check_range(self) -> DataConfig:
        if self.end is not None and self.end <= self.start:
            raise ValueError("data.end must be after data.start")
        return self


class LabelsConfig(_Section):
    horizon: int = Field(5, ge=1, le=60)
    threshold_mode: Literal["fixed", "vol_scaled"] = "vol_scaled"
    k: float = Field(0.5, gt=0)
    fixed_threshold: float = Field(0.01, gt=0)


class SplitsConfig(_Section):
    train_end: date
    val_end: date
    calib_end: date
    embargo_days: int = Field(5, ge=0)

    @model_validator(mode="after")
    def _check_order(self) -> SplitsConfig:
        if not (self.train_end < self.val_end < self.calib_end):
            raise ValueError("splits must satisfy train_end < val_end < calib_end")
        return self


class ModelsConfig(_Section):
    seed: int = 42
    xgb_trials: int = Field(50, ge=1)
    calibration: list[Literal["sigmoid", "isotonic"]]


class AbstentionConfig(_Section):
    min_max_prob: float = Field(ge=0, le=1)
    min_margin: float = Field(ge=0, le=1)
    max_entropy: float = Field(ge=0)
    min_history: int = Field(ge=1)


class DetectorWeights(_Section):
    z: float = Field(ge=0)
    rules: float = Field(ge=0)
    iforest: float = Field(ge=0)


class DetectorConfig(_Section):
    lookback: int = Field(ge=5)
    weights: DetectorWeights
    iforest_window_years: int = Field(ge=1)
    categories: list[float] = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def _check(self) -> DetectorConfig:
        w = self.weights
        if abs(w.z + w.rules + w.iforest - 1.0) > 1e-9:
            raise ValueError("detector.weights must sum to 1")
        c = self.categories
        if not (0 < c[0] < c[1] < c[2] < 100):
            raise ValueError("detector.categories must be increasing within (0, 100)")
        return self


class DecisionConfig(_Section):
    theta_buy: float = Field(ge=0, le=1)
    theta_sell: float = Field(ge=0, le=1)
    delta: float = Field(ge=0, le=1)
    rho_min: float
    sas_veto: float = Field(ge=0, le=100)
    sas_caution: float = Field(ge=0, le=100)
    min_rr: float = Field(gt=0)


class CostsConfig(_Section):
    commission_bps: float = Field(ge=0)
    slippage_bps: float = Field(ge=0)
    crypto_slippage_bps: float = Field(10, ge=0)  # plan §14.2: thinner books, wider spreads

    def round_trip(self, asset_type: str) -> float:
        """2 · (commission + slippage) as a fraction: the cost of opening and closing."""
        slip = self.crypto_slippage_bps if asset_type == "crypto" else self.slippage_bps
        return 2 * (self.commission_bps + slip) / 10_000


class RiskConfig(_Section):
    k_sl: float = Field(gt=0)
    k_tp: float = Field(gt=0)
    risk_per_trade: float = Field(gt=0, le=1)
    max_position_pct: float = Field(gt=0, le=1)
    max_gross_exposure: float = Field(gt=0)
    max_positions: int = Field(ge=1)


class BacktestConfig(_Section):
    initial_capital: float = Field(gt=0)
    allow_short: bool = False
    retrain_months: int = Field(ge=1)
    adv_participation: float = Field(gt=0, le=1)


class IndexAlertsConfig(_Section):
    """Unusual moves in market indices: prices only, separate from the detector."""

    lookback: int = Field(60, ge=20)
    unusual: float = Field(0.99, gt=0.5, lt=1)  # percentile of the reference days
    extreme: float = Field(0.999, gt=0.5, lt=1)

    @model_validator(mode="after")
    def _order(self) -> IndexAlertsConfig:
        if self.unusual >= self.extreme:
            raise ValueError("index_alerts.unusual must be below index_alerts.extreme")
        return self


class AppConfig(_Section):
    universe: list[str] = Field(min_length=1)
    benchmark: str
    indices: list[str] = Field(default_factory=list)  # tracking only, never modelled
    funds: dict[str, str] = Field(default_factory=dict)  # global fund → the index it follows
    currencies: list[str] = Field(default_factory=list)  # exchange rates against the US dollar
    index_alerts: IndexAlertsConfig = Field(default_factory=IndexAlertsConfig)
    data: DataConfig
    labels: LabelsConfig
    splits: SplitsConfig
    models: ModelsConfig
    abstention: AbstentionConfig
    detector: DetectorConfig
    decision: DecisionConfig
    costs: CostsConfig
    risk: RiskConfig
    backtest: BacktestConfig

    @model_validator(mode="after")
    def _check_universe(self) -> AppConfig:
        if self.benchmark not in self.universe:
            raise ValueError(f"benchmark {self.benchmark!r} must be in the universe")
        if len(set(self.universe)) != len(self.universe):
            raise ValueError("universe contains duplicate symbols")
        if any(s.startswith("^") for s in self.universe):
            raise ValueError("universe must not contain indices (^ symbols): list them in indices")
        if not all(s.startswith("^") for s in self.indices):
            raise ValueError("indices must be index symbols, which start with ^ (e.g. ^NSEI)")
        if len(set(self.indices)) != len(self.indices):
            raise ValueError("indices contains duplicate symbols")
        if any(not re.fullmatch("[A-Z]{3}", c) or c == "USD" for c in self.currencies):
            raise ValueError("currencies must be three-letter codes other than USD")
        if len(set(self.currencies)) != len(self.currencies):
            raise ValueError("currencies contains duplicates")
        if set(self.funds) & set(self.universe):
            raise ValueError("funds must not repeat symbols of the universe")
        if any(s.startswith("^") for s in self.funds):
            raise ValueError("funds must be tradable symbols, not indices (^ symbols)")
        return self


def load_config(path: Path | str) -> AppConfig:
    with open(path, encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return AppConfig.model_validate(raw)


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_config() -> AppConfig:
    return load_config(get_settings().quantx_config)
