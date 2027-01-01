"""SQLAlchemy ORM models: the schema in plan.md §17.

Indicators are computed on demand and are not stored per bar. Synthetic data is never mixed
silently with real bars: synthetic series use the SYN_ symbol prefix and alerts carry
label_source='synthetic'.
"""

from __future__ import annotations

import datetime as dt
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[Any]: JSON}


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


ASSET_TYPES = ("equity", "etf", "crypto", "index")
LABEL_SOURCES = ("synthetic", "documented_case", "unlabeled")
DECISIONS = ("BUY", "SELL", "HOLD", "NO_TRADE")
RUN_STATUSES = ("queued", "running", "done", "failed")
JOB_TYPES = ("ingest", "scan", "backtest", "train")
EXIT_REASONS = ("tp", "sl", "time", "signal")


# ---------------------------------------------------------------- market data


class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = (CheckConstraint(_in("asset_type", ASSET_TYPES), name="ck_asset_type"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(15), unique=True, index=True)
    name: Mapped[str | None] = mapped_column(String(200))
    asset_type: Mapped[str] = mapped_column(String(10))
    exchange: Mapped[str | None] = mapped_column(String(50))
    currency: Mapped[str | None] = mapped_column(String(10))
    timezone: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    bars: Mapped[list[OhlcvBar]] = relationship(back_populates="asset", cascade="all, delete")


class OhlcvBar(Base):
    __tablename__ = "ohlcv_bars"
    __table_args__ = (
        CheckConstraint("open > 0 AND high > 0 AND low > 0 AND close > 0", name="ck_positive"),
        CheckConstraint("high >= low", name="ck_high_low"),
        CheckConstraint("volume >= 0", name="ck_volume"),
    )

    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), primary_key=True)
    date: Mapped[dt.date] = mapped_column(Date, primary_key=True)
    open: Mapped[float] = mapped_column(Float)
    high: Mapped[float] = mapped_column(Float)
    low: Mapped[float] = mapped_column(Float)
    close: Mapped[float] = mapped_column(Float)
    volume: Mapped[float] = mapped_column(Float)
    adj_mode: Mapped[str] = mapped_column(String(20))  # e.g. "auto_adjust", "raw"
    source: Mapped[str] = mapped_column(String(20))  # provider name
    quality_flags: Mapped[int] = mapped_column(Integer, default=0)  # bitmask
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    asset: Mapped[Asset] = relationship(back_populates="bars")


class FxRate(Base):
    """Units of a currency per US dollar at the end of a day. Separate from assets, so that exchange
    rates can never enter a model, the detector or a backtest."""

    __tablename__ = "fx_rates"
    __table_args__ = (CheckConstraint("per_usd > 0", name="ck_fx_positive"),)

    currency: Mapped[str] = mapped_column(String(3), primary_key=True)
    date: Mapped[dt.date] = mapped_column(Date, primary_key=True)
    per_usd: Mapped[float] = mapped_column(Float)


class DataQualityReport(Base):
    __tablename__ = "data_quality_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), index=True)
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    rows_fetched: Mapped[int] = mapped_column(Integer)
    rows_stored: Mapped[int] = mapped_column(Integer)
    duplicates: Mapped[int] = mapped_column(Integer, default=0)
    rejected: Mapped[int] = mapped_column(Integer, default=0)
    gaps: Mapped[int] = mapped_column(Integer, default=0)
    first_date: Mapped[dt.date | None] = mapped_column(Date)
    last_date: Mapped[dt.date | None] = mapped_column(Date)
    snapshot_sha256: Mapped[str | None] = mapped_column(String(64))
    # Per-rule breakdown (missing_close, invalid_ohlc, zero_volume, gap_ranges, ...)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON)


# ---------------------------------------------------------------- models & predictions


class ModelVersion(Base):
    __tablename__ = "model_versions"
    __table_args__ = (CheckConstraint(_in("model_type", ("logreg", "xgb")), name="ck_model_type"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[str] = mapped_column(String(64), unique=True)
    model_type: Mapped[str] = mapped_column(String(10))
    calibration_method: Mapped[str | None] = mapped_column(String(20))
    horizon: Mapped[int] = mapped_column(Integer)
    threshold_mode: Mapped[str] = mapped_column(String(20))
    threshold_k: Mapped[float | None] = mapped_column(Float)
    feature_list: Mapped[list[Any]] = mapped_column(JSON)
    config: Mapped[dict[str, Any]] = mapped_column(JSON)
    data_snapshot_sha256: Mapped[str] = mapped_column(String(64))
    split_ranges: Mapped[dict[str, Any]] = mapped_column(JSON)
    artifact_path: Mapped[str] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    is_reliable: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ModelMetric(Base):
    __tablename__ = "model_metrics"
    __table_args__ = (CheckConstraint(_in("split", ("val", "calib", "test")), name="ck_split"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id"), index=True)
    split: Mapped[str] = mapped_column(String(10))
    metric_name: Mapped[str] = mapped_column(String(50))
    value: Mapped[float] = mapped_column(Float)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON)


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (
        UniqueConstraint("asset_id", "model_version_id", "as_of_date", "horizon"),
        CheckConstraint(
            "p_up BETWEEN 0 AND 1 AND p_down BETWEEN 0 AND 1 AND p_sideways BETWEEN 0 AND 1",
            name="ck_prob_range",
        ),
        CheckConstraint("abs(p_up + p_down + p_sideways - 1.0) < 1e-6", name="ck_prob_sum"),
        CheckConstraint(_in("status", ("OK", "ABSTAIN")), name="ck_pred_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"))
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id"))
    as_of_date: Mapped[dt.date] = mapped_column(Date)
    horizon: Mapped[int] = mapped_column(Integer)
    p_up: Mapped[float] = mapped_column(Float)
    p_down: Mapped[float] = mapped_column(Float)
    p_sideways: Mapped[float] = mapped_column(Float)
    raw_probs: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(10), default="OK")
    abstain_reasons: Mapped[list[Any] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------------------------------------------------------------- anomalies & signals


class AnomalyAlert(Base):
    __tablename__ = "anomaly_alerts"
    __table_args__ = (
        CheckConstraint("score BETWEEN 0 AND 100", name="ck_score"),
        CheckConstraint(_in("label_source", LABEL_SOURCES), name="ck_label_source"),
        Index("ix_alerts_asset_date", "asset_id", "detection_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"))
    detection_date: Mapped[dt.date] = mapped_column(Date)
    score: Mapped[float] = mapped_column(Float)
    category: Mapped[str] = mapped_column(String(20))
    pattern_label: Mapped[str | None] = mapped_column(String(50))
    indicators: Mapped[dict[str, Any]] = mapped_column(JSON)
    explanation: Mapped[str] = mapped_column(Text)
    label_source: Mapped[str] = mapped_column(String(20), default="unlabeled")
    detector_version: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TradingSignal(Base):
    __tablename__ = "trading_signals"
    __table_args__ = (
        CheckConstraint(_in("decision", DECISIONS), name="ck_decision"),
        Index("ix_signals_asset_date", "asset_id", "as_of_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"))
    prediction_id: Mapped[int | None] = mapped_column(ForeignKey("predictions.id"))
    as_of_date: Mapped[dt.date] = mapped_column(Date)
    decision: Mapped[str] = mapped_column(String(10))
    expected_return_gross: Mapped[float | None] = mapped_column(Float)
    expected_return_net: Mapped[float | None] = mapped_column(Float)
    entry_ref: Mapped[float | None] = mapped_column(Float)
    stop_loss: Mapped[float | None] = mapped_column(Float)
    take_profit: Mapped[float | None] = mapped_column(Float)
    risk_reward: Mapped[float | None] = mapped_column(Float)
    position_size_pct: Mapped[float | None] = mapped_column(Float)
    sas_score: Mapped[float | None] = mapped_column(Float)
    reasons: Mapped[list[Any]] = mapped_column(JSON)
    explanation: Mapped[str] = mapped_column(Text)
    config_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------------------------------------------------------------- backtesting & jobs


class BacktestRun(Base):
    __tablename__ = "backtest_runs"
    __table_args__ = (CheckConstraint(_in("status", RUN_STATUSES), name="ck_run_status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(10), default="queued")
    symbols: Mapped[list[Any]] = mapped_column(JSON)
    start_date: Mapped[dt.date] = mapped_column(Date)
    end_date: Mapped[dt.date] = mapped_column(Date)
    config: Mapped[dict[str, Any]] = mapped_column(JSON)
    model_version: Mapped[str | None] = mapped_column(String(64))
    metrics: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    benchmark_metrics: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BacktestEquity(Base):
    __tablename__ = "backtest_equity"

    run_id: Mapped[int] = mapped_column(ForeignKey("backtest_runs.id"), primary_key=True)
    date: Mapped[dt.date] = mapped_column(Date, primary_key=True)
    equity: Mapped[float] = mapped_column(Float)
    cash: Mapped[float] = mapped_column(Float)
    exposure: Mapped[float] = mapped_column(Float)
    drawdown: Mapped[float] = mapped_column(Float)
    benchmark_equity: Mapped[float | None] = mapped_column(Float)


class SimulatedTrade(Base):
    __tablename__ = "simulated_trades"
    __table_args__ = (
        CheckConstraint(_in("side", ("long", "short")), name="ck_side"),
        CheckConstraint(
            "exit_reason IS NULL OR " + _in("exit_reason", EXIT_REASONS), name="ck_exit_reason"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("backtest_runs.id"), index=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"))
    side: Mapped[str] = mapped_column(String(5))
    entry_date: Mapped[dt.date] = mapped_column(Date)
    entry_price: Mapped[float] = mapped_column(Float)
    exit_date: Mapped[dt.date | None] = mapped_column(Date)
    exit_price: Mapped[float | None] = mapped_column(Float)
    quantity: Mapped[float] = mapped_column(Float)
    costs: Mapped[float] = mapped_column(Float, default=0.0)
    pnl: Mapped[float | None] = mapped_column(Float)
    return_pct: Mapped[float | None] = mapped_column(Float)
    exit_reason: Mapped[str | None] = mapped_column(String(10))
    signal_id: Mapped[int | None] = mapped_column(ForeignKey("trading_signals.id"))


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint(_in("type", JOB_TYPES), name="ck_job_type"),
        CheckConstraint(_in("status", RUN_STATUSES), name="ck_job_status"),
        CheckConstraint("progress BETWEEN 0 AND 1", name="ck_job_progress"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10), default="queued")
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    result_ref: Mapped[str | None] = mapped_column(String(200))
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
