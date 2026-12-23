"""Walk-forward predictions, backtest statistics, the backtest service and the backtest API."""

from __future__ import annotations

import math
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.backtesting.engine import Settings
from app.backtesting.stats import (
    bootstrap_sharpe_ci,
    deflated_sharpe,
    lo_standard_error,
    random_signals,
)
from app.core import config as config_module
from app.core.config import AbstentionConfig, get_config
from app.data.loader import SnapshotData
from app.decision.engine import Thresholds
from app.features.feature_pipeline import build_dataset
from app.prediction.walk_forward import Recipe, reasons_list, walk_forward
from app.prediction.wf_store import latest_run, load_run, save_run
from app.services import anomaly_service, live_service
from app.services.backtest_service import Spec, periods, run_backtest, signals_from_predictions
from tests.helpers import make_bars
from tests.test_api_market import store

RECIPE = Recipe("logreg", {"C": 0.01}, "sigmoid")


def series(n: int, seed: int, start: str = "2012-01-02") -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    b = make_bars(n, start=start, seed=seed)
    b["volume"] = 50_000 * np.exp(rng.normal(0, 0.2, n))
    return b.assign(quality_flags=0)


@pytest.fixture(scope="module")
def data() -> SnapshotData:
    bars = {s: series(2_400, i) for i, s in enumerate(("SPY", "AAA", "BBB"))}  # → 2021
    return SnapshotData(Path("."), "test", {}, {"SPY": {"asset_type": "etf"}}, bars)


@pytest.fixture(scope="module")
def wf(data: SnapshotData) -> tuple[pd.DataFrame, list]:  # type: ignore[type-arg]
    # Random-walk data gives near-flat probabilities that the real abstention rules (rightly)
    # reject; loosen them so the backtest path has signals to work with.
    cfg = get_config()
    loose = cfg.model_copy(
        update={
            "abstention": AbstentionConfig(
                min_max_prob=0.0, min_margin=0.0, max_entropy=1.1, min_history=1
            )
        }
    )
    return walk_forward(build_dataset(data, cfg), RECIPE, loose, 2019, 2020)


# ---------------------------------------------------------------- walk-forward


def test_folds_use_only_the_past(wf: tuple[pd.DataFrame, list]) -> None:  # type: ignore[type-arg]
    preds, folds = wf
    assert [f.year for f in folds] == [2019, 2020]
    for f in folds:
        year_start = pd.Timestamp(year=f.year, month=1, day=1)
        assert pd.Timestamp(f.fit_end) < pd.Timestamp(year=f.year - 1, month=1, day=1)
        assert pd.Timestamp(f.calib_start) >= pd.Timestamp(year=f.year - 1, month=1, day=1)
        assert pd.Timestamp(f.calib_end) < year_start
        rows = preds.loc[preds["fold"] == f.year]
        assert (rows["date"].dt.year == f.year).all() and len(rows) == f.predict_rows
        assert set(f.class_returns["mu"]) == {"DOWN", "SIDEWAYS", "UP"}
    np.testing.assert_allclose(preds[["p_down", "p_side", "p_up"]].sum(axis=1), 1, atol=1e-9)
    assert set(preds["status"]) <= {"OK", "ABSTAIN"}


def test_unreliable_folds_abstain(wf: tuple[pd.DataFrame, list]) -> None:  # type: ignore[type-arg]
    preds, folds = wf
    for f in folds:
        rows = preds.loc[preds["fold"] == f.year]
        if not f.reliable:
            assert (rows["status"] == "ABSTAIN").all()
            assert all("MODEL_UNRELIABLE" in r for r in rows["reasons"])
    assert reasons_list("A;B") == ["A", "B"] and reasons_list("") == []
    assert reasons_list(float("nan")) == []


def test_store_round_trip(wf: tuple[pd.DataFrame, list], tmp_path: Path) -> None:  # type: ignore[type-arg]
    preds, folds = wf
    folder = save_run(preds, folds, RECIPE, tmp_path, {"note": "x"})
    assert latest_run(tmp_path) == folder
    back, meta = load_run(root=tmp_path)
    assert len(back) == len(preds) and meta["recipe"]["model_type"] == "logreg"
    assert [f["year"] for f in meta["folds"]] == [2019, 2020] and meta["note"] == "x"
    np.testing.assert_allclose(back["p_up"], preds["p_up"])


# ---------------------------------------------------------------- statistics


def test_sharpe_statistics() -> None:
    rng = np.random.default_rng(0)
    r = rng.normal(0.001, 0.01, 1_000)
    sr = r.mean() / r.std(ddof=1) * math.sqrt(252)
    lo, hi = bootstrap_sharpe_ci(r, 252)
    assert lo < sr < hi and hi - lo < 3
    assert lo_standard_error(r, 252) == pytest.approx(
        math.sqrt((1 + 0.5 * (sr / math.sqrt(252)) ** 2) / 1_000) * math.sqrt(252)
    )
    assert math.isnan(bootstrap_sharpe_ci(r[:10], 252)[0])
    assert all(math.isnan(x) for x in bootstrap_sharpe_ci(np.zeros(500), 252))  # flat curve
    # more trials → a higher bar → lower deflated Sharpe
    one, many = deflated_sharpe(r, 1), deflated_sharpe(r, 100)
    assert 0 <= many < one <= 1
    assert deflated_sharpe(rng.normal(0.01, 0.01, 500), 100) > 0.99  # a real edge survives
    assert deflated_sharpe(rng.normal(0.0, 0.01, 500), 100) < 0.5


def test_random_signals_keep_counts() -> None:
    sig = pd.DataFrame(
        {
            "symbol": ["A", "A", "B", "B"],
            "decision": ["BUY", "BUY", "BUY", "HOLD"],
            "date": pd.to_datetime(["2020-01-01"] * 4),
        }
    )
    cands = pd.DataFrame(
        {
            "symbol": ["A"] * 10 + ["B"] * 10,
            "date": list(pd.bdate_range("2020-01-01", periods=10)) * 2,
        }
    )
    out = random_signals(sig, cands, seed=1)
    assert out.groupby("symbol").size().to_dict() == {"A": 2, "B": 1}
    assert not random_signals(sig, cands, 1).equals(random_signals(sig, cands, 2))


# ---------------------------------------------------------------- backtest service


def test_gate_controls_trading(data: SnapshotData, wf: tuple[pd.DataFrame, list]) -> None:  # type: ignore[type-arg]
    preds, folds = wf
    meta = {"folds": [f.__dict__ for f in folds], "run": "test"}
    cfg = get_config()
    t = Thresholds.from_config(cfg.decision)
    gated = signals_from_predictions(preds, meta, None, t, cfg, reliability_gate=True)
    if not any(f.reliable for f in folds):
        assert (gated["decision"] == "NO_TRADE").all()
    loose = t.replace(theta_buy=0.0, theta_sell=1.0, delta=0.0, rho_min=-1.0)
    free = signals_from_predictions(preds, meta, None, loose, cfg, reliability_gate=False)
    assert len(free) == len(preds) and (free["decision"] == "BUY").any()
    assert not free["reasons"].str.contains("MODEL_UNRELIABLE").any()

    spec = Spec(
        ["AAA", "BBB"],
        pd.Timestamp("2019-01-01").date(),
        pd.Timestamp("2020-12-31").date(),
        Settings(),
        loose,
        False,
        random_seeds=5,
    )
    out = run_backtest(data.bars, {}, preds, meta, None, spec, cfg)
    assert out.metrics["n_trades"] > 0 and out.signal_counts["BUY"] > 0
    assert set(out.stats) >= {
        "sharpe_ci95",
        "deflated_sharpe",
        "cost_sensitivity",
        "random_baseline",
    }
    costs = [c["total_costs"] for c in out.stats["cost_sensitivity"]]
    assert costs[0] == 0 and costs == sorted(costs)
    assert out.stats["random_baseline"]["seeds"] == 5
    assert out.benchmark["date"].min() >= pd.Timestamp("2019-01-01")
    # results split at the project's split boundaries; chained returns compound to the total
    parts = out.stats["periods"]
    assert [p["period"] for p in parts] == ["validation"]  # 2019–2020 lies inside validation
    assert parts[0]["total_return"] == pytest.approx(out.metrics["total_return"], rel=1e-9)
    assert parts[0]["n_trades"] == out.metrics["n_trades"]


# ---------------------------------------------------------------- API


@pytest.fixture
def api(
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    wf: tuple[pd.DataFrame, list],
    data: SnapshotData,
) -> Iterator[TestClient]:  # type: ignore[type-arg]
    monkeypatch.setenv("QUANTX_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    config_module.get_settings.cache_clear()
    live_service.clear_cache()
    anomaly_service.clear_cache()
    for sym, b in data.bars.items():
        store(sym, b, "etf" if sym == "SPY" else "equity")
    preds, folds = wf
    save_run(preds, folds, RECIPE, tmp_path / "artifacts")
    yield client
    anomaly_service.clear_cache()


def test_backtest_api(api: TestClient) -> None:
    body = {
        "symbols": ["aaa", "BBB"],
        "start": "2019-01-02",
        "end": "2020-12-31",
        "reliability_gate": False,
        "thresholds": {"theta_buy": 0.0, "theta_sell": 1.0, "delta": 0.0, "rho_min": -1.0},
    }
    r = api.post("/api/v1/backtests", json=body)
    assert r.status_code == 202
    ids = r.json()
    job = api.get(f"/api/v1/jobs/{ids['job_id']}").json()
    assert job["status"] == "done", job["error"]
    res = api.get(f"/api/v1/backtests/{ids['run_id']}").json()
    assert res["status"] == "done" and res["meta"]["data_nature"] == "simulated"
    assert res["metrics"]["n_trades"] > 0 and res["includes_test_period"] is False
    assert res["metrics"]["walk_forward_run"] and "recipe" in res["metrics"]
    curve = res["equity_curve"]
    assert curve[0]["date"] >= "2019-01-02" and all(p["drawdown"] <= 0 for p in curve)
    trades = api.get(f"/api/v1/backtests/{ids['run_id']}/trades?page_size=2").json()
    assert trades["total"] == res["metrics"]["n_trades"] and len(trades["trades"]) == 2
    listed = api.get("/api/v1/backtests").json()
    assert listed[0]["run_id"] == ids["run_id"] and listed[0]["n_trades"] > 0


def test_backtest_api_validation(api: TestClient) -> None:
    base = {"symbols": ["AAA"], "start": "2019-01-02", "end": "2020-12-31"}
    assert api.post("/api/v1/backtests", json={**base, "end": "2019-06-01"}).status_code == 422
    assert api.post("/api/v1/backtests", json={**base, "symbols": []}).status_code == 422
    r = api.post("/api/v1/backtests", json={**base, "allow_short": True})
    assert r.status_code == 400
    assert api.post("/api/v1/backtests", json={**base, "symbols": ["ZZZ"]}).status_code == 404
    assert api.get("/api/v1/backtests/999").json()["error"]["code"] == "RUN_NOT_FOUND"
    # predictions outside the walk-forward run → the job fails with a clear message
    r = api.post("/api/v1/backtests", json={**base, "start": "2015-01-02", "end": "2016-12-31"})
    job = api.get(f"/api/v1/jobs/{r.json()['job_id']}").json()
    assert job["status"] == "failed" and "walk-forward" in job["error"]


def test_prediction_history(api: TestClient) -> None:
    body = api.get("/api/v1/predictions/AAA/history?start=2019-03-01&end=2019-03-31").json()
    pts = body["points"]
    assert pts and all("2019-03-01" <= p["as_of"] <= "2019-03-31" for p in pts)
    assert all(p["fold"] == 2019 for p in pts)
    p = pts[0]["probabilities"]
    assert abs(p["up"] + p["down"] + p["sideways"] - 1) < 1e-6
    assert pts[0]["realized"] in ("UP", "DOWN", "SIDEWAYS")
    for q in pts:
        assert (q["predicted_class"] is None) == (q["status"] == "ABSTAIN")


def test_periods_chain_to_the_total() -> None:
    """Splitting at the split boundaries loses nothing: period returns compound to the total."""
    cfg = get_config()
    dates = pd.bdate_range("2018-06-01", "2023-06-30")
    rng = np.random.default_rng(3)
    equity = 100_000 * np.cumprod(1 + rng.normal(0.0003, 0.01, len(dates)))
    eq = pd.DataFrame({"date": dates, "equity": equity})
    trades = pd.DataFrame(
        {"entry_date": pd.to_datetime(["2018-07-02", "2019-03-01", "2021-05-03", "2023-01-03"])}
    )
    result = SimpleNamespace(equity=eq, trades=trades)
    parts = periods(result, eq.assign(equity=equity * 1.1), cfg)  # type: ignore[arg-type]
    assert [p["period"] for p in parts] == [
        "before validation",
        "validation",
        "calibration",
        "test",
    ]
    total = np.prod([1 + p["total_return"] for p in parts]) - 1
    assert total == pytest.approx(equity[-1] / equity[0] - 1, rel=1e-9)
    assert [p["n_trades"] for p in parts] == [1, 1, 1, 1]
    assert parts[1]["start"] >= "2019-01-01" and parts[1]["end"] <= "2020-12-31"
    assert "in sample for the thresholds" in parts[1]["role"]
