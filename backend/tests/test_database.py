from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models import Asset, ModelVersion, OhlcvBar, Prediction

EXPECTED_TABLES = {
    "assets",
    "ohlcv_bars",
    "fx_rates",
    "data_quality_reports",
    "model_versions",
    "model_metrics",
    "predictions",
    "anomaly_alerts",
    "trading_signals",
    "backtest_runs",
    "backtest_equity",
    "simulated_trades",
    "jobs",
}


def test_all_tables_created(engine: Engine) -> None:
    assert set(inspect(engine).get_table_names()) == EXPECTED_TABLES


def test_wal_and_foreign_keys_enabled(engine: Engine) -> None:
    with engine.connect() as c:
        assert c.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert c.execute(text("PRAGMA foreign_keys")).scalar() == 1


def test_bar_primary_key_is_asset_and_date(session: Session) -> None:
    a = _asset(session)
    session.add(_bar(a.id, date(2024, 1, 2)))
    session.commit()
    session.add(_bar(a.id, date(2024, 1, 2)))
    with pytest.raises(IntegrityError):
        session.commit()


def test_bar_rejects_inconsistent_ohlc(session: Session) -> None:
    a = _asset(session)
    session.add(_bar(a.id, date(2024, 1, 2), high=0.4, low=0.5))
    with pytest.raises(IntegrityError):
        session.commit()


def test_bar_requires_existing_asset(session: Session) -> None:
    session.add(_bar(999, date(2024, 1, 2)))
    with pytest.raises(IntegrityError):
        session.commit()


def test_asset_type_is_constrained(session: Session) -> None:
    session.add(Asset(symbol="X", asset_type="bond"))
    with pytest.raises(IntegrityError):
        session.commit()


@pytest.mark.parametrize(
    ("probs", "ok"),
    [((0.2, 0.3, 0.5), True), ((0.2, 0.3, 0.6), False), ((-0.1, 0.6, 0.5), False)],
)
def test_prediction_probabilities_checked(
    session: Session, probs: tuple[float, float, float], ok: bool
) -> None:
    a = _asset(session)
    mv = ModelVersion(
        version="v1",
        model_type="xgb",
        horizon=5,
        threshold_mode="vol_scaled",
        feature_list=[],
        config={},
        data_snapshot_sha256="0" * 64,
        split_ranges={},
        artifact_path="x",
    )
    session.add(mv)
    session.flush()
    p_down, p_side, p_up = probs
    session.add(
        Prediction(
            asset_id=a.id,
            model_version_id=mv.id,
            as_of_date=date(2024, 1, 2),
            horizon=5,
            p_up=p_up,
            p_down=p_down,
            p_sideways=p_side,
        )
    )
    if ok:
        session.commit()
    else:
        with pytest.raises(IntegrityError):
            session.commit()


def _asset(s: Session) -> Asset:
    a = Asset(symbol="AAPL", asset_type="equity")
    s.add(a)
    s.flush()
    return a


def _bar(asset_id: int, d: date, high: float = 2.0, low: float = 0.5) -> OhlcvBar:
    return OhlcvBar(
        asset_id=asset_id,
        date=d,
        open=1.0,
        high=high,
        low=low,
        close=1.5,
        volume=100,
        adj_mode="auto_adjust",
        source="test",
    )
