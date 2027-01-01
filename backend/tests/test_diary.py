"""The forecast diary: forecasts in time only, never changed, and scored against what happened."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.config import AppConfig, get_config, get_settings
from app.core.exceptions import ProviderError
from app.diary import forecasts, scoring, store
from app.diary.run import DiaryBusy, run
from app.prediction import volatility as vol
from tests.helpers import make_bars, write_csv_dir
from tests.test_global_funds import NIFTY, Provider
from tests.test_volatility import _save

FRIDAY = date(2025, 10, 31)
# 06:15 in India on the Saturday: New York has closed, and nothing opens before Monday
SATURDAY = datetime(2025, 11, 1, 0, 45, tzinfo=UTC)


@pytest.fixture
def world(tmp_db_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setenv("QUANTX_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setenv("QUANTX_DIARY_DIR", str(tmp_path / "diary"))
    get_settings.cache_clear()
    _save(tmp_path / "artifacts")
    bars = {"SPY": make_bars(560, start="2024-01-02"), NIFTY: make_bars(560, "2024-01-02", seed=1)}
    write_csv_dir(tmp_path / "csv", bars)
    sqlite3.connect(tmp_db_path).close()
    cfg = get_config().model_copy(update={"universe": ["SPY"], "funds": {NIFTY: "Nifty 50"}})
    return {"folder": tmp_path / "diary", "db": tmp_db_path, "cfg": cfg, "bars": bars,
            "provider": Provider(tmp_path / "csv")}  # fmt: skip


def go(w: dict[str, Any], now: datetime, **kw: Any) -> dict[str, Any]:
    from app.database.init_db import init_db

    init_db()
    return run(w["folder"], w["db"], w["cfg"], kw.get("provider", w["provider"]), lambda: now, 0)


def page(w: dict[str, Any]) -> dict[str, Any]:
    return json.loads((w["folder"] / "summary.json").read_text())  # type: ignore[no-any-return]


def test_deadline_is_the_next_opening() -> None:
    def at(kind: str, tz: str | None, day: date) -> str:
        return forecasts.deadline(kind, tz, day).strftime("%a %H:%M")

    assert at("equity", "America/New_York", date(2027, 1, 7)) == "Fri 14:30"
    assert at("equity", None, date(2027, 1, 8)) == "Mon 14:30"  # over the weekend
    assert at("equity", "America/New_York", date(2027, 3, 15)) == "Tue 13:30"  # summer time
    assert at("etf", "Asia/Kolkata", date(2027, 1, 7)) == "Fri 03:45"
    assert at("etf", "Asia/Tokyo", date(2027, 1, 7)) == "Thu 23:00"
    assert at("crypto", "UTC", date(2027, 1, 8)) == "Sun 00:00"


def test_forecasts_are_saved_once_and_scored_from_later_prices(world: dict[str, Any]) -> None:
    first = go(world, SATURDAY)
    assert first["saved"] == 4 and first["scored"] == 0  # two symbols, 5 and 20 sessions
    assert go(world, SATURDAY + timedelta(hours=1))["already"] == ["SPY", NIFTY]

    week_later = go(world, SATURDAY + timedelta(days=7))
    assert week_later["scored"] == 2  # the 5-session ones
    d = page(world)
    assert (d["runs"], d["saved"], d["scored"], d["intact"]) == (3, 8, 2, True)
    spy = next(f for f in d["recent"] if f["symbol"] == "SPY")
    close = world["bars"]["SPY"].set_index("date")["close"]
    assert spy["as_of"] == FRIDAY.isoformat() and spy["outcome"]["date"] == "2025-11-07"
    assert spy["outcome"]["price"] == pytest.approx(close["2025-11-07"])
    assert spy["outcome"]["inside"] == (
        spy["range_low"] <= spy["outcome"]["price"] <= spy["range_high"]
    )
    # Monday to Thursday had no run: lost, and not filled in afterwards
    assert [(x["date"], x["saved"], x["missed"]) for x in d["days"]] == [
        ("2025-10-31", 2, 0),
        ("2025-11-03", 0, 2),
        ("2025-11-04", 0, 2),
        ("2025-11-05", 0, 2),
        ("2025-11-06", 0, 2),
        ("2025-11-07", 2, 0),
    ]
    assert {r["sessions"]: r["periods"] for r in d["ranges"]} == {5: 1}
    assert len(list((world["folder"] / "csv").glob("*.csv"))) == 2


def test_forecast_uses_no_later_price(world: dict[str, Any], tmp_path: Path) -> None:
    """The provider already knows the following weeks; changing them must change nothing."""
    go(world, SATURDAY)
    other = {s: b.copy() for s, b in world["bars"].items()}
    for b in other.values():
        b.loc[b["date"] > pd.Timestamp(FRIDAY), ["open", "high", "low", "close"]] *= 3
    write_csv_dir(tmp_path / "other", other)
    again = world | {"folder": tmp_path / "again", "provider": Provider(tmp_path / "other")}
    go(again, SATURDAY)
    assert page(world)["latest"] == page(again)["latest"]


def test_a_late_run_saves_nothing(world: dict[str, Any]) -> None:
    monday = datetime(2025, 11, 3, 3, 46, tzinfo=UTC)  # India has opened, New York has not
    out = go(world, monday)
    assert out["late"] == [NIFTY] and out["saved"] == 2


def test_a_run_that_crosses_the_opening_is_judged_when_saving(world: dict[str, Any]) -> None:
    start = datetime(2025, 11, 3, 3, 44, tzinfo=UTC)
    times = iter([start, start, start])  # prices, scoring, forecasts …
    from app.database.init_db import init_db

    init_db()
    late = start + timedelta(minutes=2)
    out = run(world["folder"], world["db"], world["cfg"], world["provider"],
              lambda: next(times, late), 0)  # fmt: skip
    assert out["late"] == [NIFTY] and out["saved"] == 2


def test_the_main_database_is_not_touched(world: dict[str, Any]) -> None:
    from app.database.init_db import init_db

    init_db()
    before = world["db"].read_bytes()
    go(world, SATURDAY)
    assert world["db"].read_bytes() == before


def test_failed_downloads_are_retried_and_reported(world: dict[str, Any], tmp_path: Path) -> None:
    class Flaky(Provider):
        calls = 0

        def fetch_ohlcv(self, symbol: str, start: date, end: date | None) -> pd.DataFrame:
            if symbol == NIFTY:
                raise ProviderError("down")
            Flaky.calls += 1
            if Flaky.calls < 3:
                raise ProviderError("still waking up")
            return super().fetch_ohlcv(symbol, start, end)

    out = go(world, SATURDAY, provider=Flaky(tmp_path / "csv"))
    assert out["saved"] == 2 and out["not_updated"] == [NIFTY]
    assert page(world)["last_notes"]["not_updated"] == [NIFTY]


def test_saved_rows_cannot_be_changed_unnoticed(world: dict[str, Any]) -> None:
    go(world, SATURDAY)
    go(world, SATURDAY + timedelta(days=7))
    con = store.connect(world["folder"] / "diary.db")
    for sql in (
        "UPDATE forecasts SET close = 1",
        "DELETE FROM forecasts",
        "UPDATE outcomes SET move = 0",
        "DELETE FROM runs",
    ):
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            con.execute(sql)
    assert store.broken_runs(con) == []
    con.execute("DROP TRIGGER forecasts_no_update")  # someone goes around the lock
    con.execute("UPDATE forecasts SET simple_low = -9 WHERE id = 1")
    assert store.broken_runs(con) == [1]
    con.close()


def test_only_one_run_at_a_time(world: dict[str, Any]) -> None:
    import fcntl

    world["folder"].mkdir()
    with open(world["folder"] / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with pytest.raises(DiaryBusy):
            go(world, SATURDAY)


def _done(**kw: Any) -> dict[str, Any]:
    row: dict[str, Any] = dict.fromkeys(store.COLUMNS)
    row |= {"symbol": "A", "grp": vol.GROUPS[0], "sessions": 5, "shown": "formula", "tau": 0.01}
    row |= {"as_of": "2027-01-04", "end_date": "2027-01-11", "variance": 1e-4}
    row |= {"formula_var": 1e-4, "formula_low": -0.02, "formula_high": 0.02}
    row |= {"simple_var": 2e-4, "simple_low": -0.05, "simple_high": 0.05}
    row |= {"p_down": 0.2, "p_sideways": 0.3, "p_up": 0.5}
    row |= {"base_down": 0.3, "base_sideways": 0.4, "base_up": 0.3}
    return row | kw


def test_scores_against_the_simple_guesses() -> None:
    done = pd.DataFrame(
        [
            _done(move=0.03),  # up; outside the shown range, inside the simple one
            _done(move=0.0, symbol="B"),  # sideways
            _done(move=-0.015, as_of="2027-01-06", end_date="2027-01-13"),  # down, overlapping
            _done(move=0.015, as_of="2027-01-11", end_date="2027-01-18"),  # up, a new period
        ]
    )
    (g,) = scoring._by_group(done)
    assert (g["scored"], g["periods"], g["inside"], g["inside_simple"]) == (4, 2, 0.75, 1.0)
    assert g["volatility_error"] == pytest.approx(0)
    assert g["volatility_error_simple"] == pytest.approx(0.5 - np.log(0.5) - 1)
    (d,) = scoring._direction(done)
    assert d["log_loss"] == pytest.approx(-np.log([0.5, 0.3, 0.2, 0.5]).mean())
    assert d["log_loss_simple"] == pytest.approx(-np.log([0.3, 0.4, 0.3, 0.3]).mean())
    assert (d["right"], d["right_simple"]) == (0.5, 0.25)
    assert [c["inside"] for c in scoring._course(done, 5)] == [0.5, pytest.approx(2 / 3), 0.75]


def test_base_rates_stop_at_the_development_years() -> None:
    cfg: AppConfig = get_config()
    until = cfg.splits.calib_end
    ends = pd.to_datetime([until, until, until + timedelta(days=1)])
    labels = pd.DataFrame({"label": [2.0, 2.0, 0.0], "label_end": ends})
    assert forecasts._base_rates([labels], until) == [1 / 5, 1 / 5, 3 / 5]


def test_endpoint_before_and_after_the_first_run(world: dict[str, Any], client: TestClient) -> None:
    empty = client.get("/api/v1/diary").json()
    assert empty["updated_at"] is None and empty["latest"] == []
    go(world, SATURDAY)
    go(world, SATURDAY + timedelta(days=7))
    body = client.get("/api/v1/diary").json()
    assert body["scored"] == 2 and len(body["latest"]) == 4
    assert body["meta"]["data_as_of"] == "2025-11-07"
    assert body["last_notes"]["problems"]  # no trained model here: said, not hidden
