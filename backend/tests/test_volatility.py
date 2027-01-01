"""Volatility forecast: no look-ahead, the fitted formula, the fallback rule and the endpoint."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_config
from app.data.loader import SnapshotData
from app.data.types import QualityFlag
from app.features.splits import TestSetLocked, select
from app.prediction import volatility as vol
from tests.helpers import make_bars, write_csv_dir
from tests.test_global_funds import NIFTY, _ingest

BEST = vol.CANDIDATES["own volatility + daily ranges"]


def clustered(n: int = 2500, seed: int = 0, start: str = "2010-01-04") -> pd.DataFrame:
    """Prices whose calm and wild spells persist, which is what the formula should learn."""
    rng = np.random.default_rng(seed)
    log_sd = np.zeros(n)
    for i in range(1, n):
        log_sd[i] = 0.97 * log_sd[i - 1] + 0.15 * rng.normal()
    r = 0.01 * np.exp(log_sd) * rng.normal(size=n)
    close = 100 * np.exp(np.cumsum(r))
    spread = np.exp(0.01 * np.exp(log_sd) * (0.5 + rng.random(n)))
    return pd.DataFrame(
        {
            "date": pd.bdate_range(start, periods=n),
            "open": close,
            "high": close * spread,
            "low": close / spread,
            "close": close,
            "volume": 1e6,
            "quality_flags": 0,
        }
    )


def test_measures_match_a_direct_calculation() -> None:
    bars = make_bars(400)
    m = vol.measures(bars)
    r = np.log(bars["close"]).diff()
    t = 300
    assert np.exp(m["var_20"][t]) == pytest.approx((r[t - 19 : t + 1] ** 2).mean())
    assert m["actual_5"][t] == pytest.approx((r[t + 1 : t + 6] ** 2).mean())
    assert m["move_5"][t] == pytest.approx(r[t + 1 : t + 6].sum())
    assert m["end_5"][t] == bars["date"][t + 5]
    assert m["actual_20"].tail(20).isna().all()


def test_features_never_use_later_prices() -> None:
    bars = make_bars(400)
    changed = bars.copy()
    changed.loc[301:, ["open", "high", "low", "close"]] *= 3
    cols = [*vol.OWN, *vol.RANGES, "ewma"]
    a, b = (vol.measures(x).loc[:300, cols] for x in (bars, changed))
    pd.testing.assert_frame_equal(a, b)


def test_gaps_are_not_bridged() -> None:
    bars = make_bars(400)
    bars["quality_flags"] = 0
    bars.loc[200, "quality_flags"] = int(QualityFlag.AFTER_GAP)
    m = vol.measures(bars)
    assert np.isnan(m["var_5"][203]) and not np.isnan(m["var_5"][205])
    assert np.isnan(m["actual_5"][197]) and not np.isnan(m["actual_5"][194])


def test_global_funds_get_the_previous_us_session() -> None:
    bars = make_bars(400)
    assets: dict[str, dict[str, Any]] = {
        "SPY": {"asset_type": "etf", "timezone": "America/New_York"},
        "F.NS": {"asset_type": "etf", "timezone": "Asia/Kolkata"},
    }
    data = SnapshotData(Path("."), "x", {}, assets, {"SPY": bars, "F.NS": bars})
    f = vol.build(data, "SPY").set_index(["symbol", "date"])["spy_var_5"]
    days = bars["date"]
    assert f["SPY", days[300]] != f["SPY", days[299]]
    assert f["F.NS", days[300]] == f["SPY", days[299]]


def test_formula_learns_persistence_and_keeps_the_test_split_locked() -> None:
    data = SnapshotData(Path("."), "x", {}, {}, {"SPY": clustered(3400)})
    rows = vol.labelled(vol.build(data, "SPY"), 5, get_config().splits)
    with pytest.raises(TestSetLocked):
        select(rows, "test")
    train, val = select(rows, "train"), select(rows, "val")
    assert (train["end_5"] <= pd.Timestamp("2018-12-31")).all()
    f = vol.fit(train, BEST, 5)
    loss = vol.losses(val, 5, {"formula": f})
    assert loss["formula"].mean() < loss[list(vol.SIMPLE)].mean().min()
    ratio = train["actual_5"].to_numpy() / f.variance(train)
    assert ratio.mean() == pytest.approx(1, abs=0.02)  # right on average
    q = vol.move_quantiles(train, f, 5)
    assert vol.coverage(train, f, 5, q) == pytest.approx(vol.RANGE_SHARE, abs=0.01)


def test_qlike_is_zero_only_when_right() -> None:
    got = vol.qlike(np.array([1.0, 2.0, 0.5]), np.ones(3))
    assert got[0] == 0 and (got[1:] > 0).all() and got[2] < got[1]


def _save(root: Path) -> dict[str, Any]:
    """Formula passes for US assets over 5 sessions only."""
    plain = {"features": ["ewma"], "weights": [1.0], "intercept": 0.0}
    entry = {
        "formula": {"features": ["var_20"], "weights": [1.0], "intercept": float(np.log(4))}
        | {"move_quantiles": [-1.0, 1.5]},
        "simple": plain | {"move_quantiles": [-1.0, 1.0]},
    }
    horizons = {
        str(h): entry
        | {
            "groups": {
                g: {
                    "better": h == 5 and g == vol.GROUPS[0],
                    "improvement": 0.1,
                    "range_coverage": {"formula": 0.7, "simple": 0.8},
                }
                for g in vol.GROUPS
            }
        }
        for h in vol.HORIZONS
    }
    meta = {"horizons": horizons, "checked_on": ["2021-01-08", "2022-06-25"], "range_share": 0.8}
    vol.save(root, meta)
    return vol.newest(root)


def test_endpoint_covers_assets_and_funds(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import get_settings

    monkeypatch.setenv("QUANTX_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    get_settings.cache_clear()
    spy = make_bars(500, start="2024-01-02")
    write_csv_dir(tmp_path / "csv", {"SPY": spy, NIFTY: make_bars(500, start="2024-01-02", seed=1)})
    _ingest(tmp_path / "csv", ["SPY", NIFTY])
    missing = client.get("/api/v1/volatility")
    assert missing.status_code == 503 and "volatility.py" in missing.json()["error"]["message"]

    _save(tmp_path / "artifacts")
    body = client.get("/api/v1/volatility").json()
    found = {f["symbol"]: f for f in body["forecasts"]}
    assert set(found) == {"SPY", NIFTY}
    five, twenty = found["SPY"]["horizons"]
    assert (five["method"], twenty["method"]) == ("formula", "simple")
    assert {h["method"] for h in found[NIFTY]["horizons"]} == {"simple"}
    r = np.log(spy["close"]).diff().tail(20)
    daily = 2 * float(np.sqrt((r**2).mean()))  # the test formula is 4 × the 20-day variance
    close = float(spy["close"].iloc[-1])
    assert five["volatility"] == pytest.approx(daily * np.sqrt(252), rel=1e-6)
    assert five["range_low"] == pytest.approx(close * np.exp(-daily * np.sqrt(5)), rel=1e-6)
    assert five["range_high"] == pytest.approx(close * np.exp(1.5 * daily * np.sqrt(5)), rel=1e-6)
    shown = {(c["group"], c["sessions"]): c["range_coverage"] for c in body["checks"]}
    assert shown["US stocks and ETFs", 5] == 0.7 and shown["Crypto", 5] == 0.8


def test_short_history_gets_no_forecast(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.core.config import get_settings

    monkeypatch.setenv("QUANTX_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    get_settings.cache_clear()
    write_csv_dir(tmp_path / "csv", {"SPY": make_bars(200, start="2024-01-02")})
    _ingest(tmp_path / "csv", ["SPY"])
    _save(tmp_path / "artifacts")
    assert client.get("/api/v1/volatility").json()["forecasts"] == []


def test_the_saved_experiment_is_usable() -> None:
    """The versioned artifact: every group and horizon has something to show."""
    meta = vol.newest(Path(__file__).resolve().parents[2] / "ml" / "artifacts")
    for h in vol.HORIZONS:
        for g in vol.GROUPS:
            method, entry = vol.used(meta, g, h)
            assert method in ("formula", "simple")
            assert len(entry["weights"]) == len(entry["features"])
            assert entry["move_quantiles"][0] < 0 < entry["move_quantiles"][1]
            assert 0.7 < meta["horizons"][str(h)]["groups"][g]["range_coverage"][method] < 0.9
