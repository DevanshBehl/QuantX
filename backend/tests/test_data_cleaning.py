"""Cleaning rules (plan §8 table), one test per rule plus property-based invariants."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.data.cleaning import clean_bars
from app.data.types import QualityFlag
from tests.helpers import make_bars

AS_OF = date(2030, 1, 1)


def _clean(df: pd.DataFrame, asset_type: str = "equity", **kw):  # type: ignore[no-untyped-def]
    return clean_bars(df, asset_type, cutoff=kw.pop("cutoff", AS_OF), **kw)  # type: ignore[arg-type]


def test_clean_series_passes_untouched() -> None:
    df = make_bars(60)
    r = _clean(df)
    assert r.stats.rows_out == 60 and r.stats.rejected == 0
    assert (r.bars["quality_flags"] == 0).all()
    pd.testing.assert_frame_equal(r.bars.drop(columns="quality_flags"), df)


def test_duplicates_keep_last_fetched_row() -> None:
    df = make_bars(5)
    fix = df.iloc[[2]].assign(close=df.loc[2, "close"] * 1.001)
    r = _clean(pd.concat([df, fix], ignore_index=True))
    assert r.stats.duplicates == 1 and r.stats.rows_out == 5
    assert r.bars.loc[2, "close"] == fix["close"].iloc[0]


def test_missing_close_dropped() -> None:
    df = make_bars(10)
    df.loc[3, "close"] = np.nan
    r = _clean(df)
    assert r.stats.missing_close == 1 and r.stats.rows_out == 9


@pytest.mark.parametrize("col", ["open", "high", "low"])
def test_missing_open_high_low_dropped_not_synthesized(col: str) -> None:
    df = make_bars(10)
    df.loc[4, col] = np.nan
    r = _clean(df)
    assert r.stats.missing_ohl == 1
    assert df.loc[4, "date"] not in set(r.bars["date"])


@pytest.mark.parametrize(
    "corrupt",
    [
        {"high": 0.5},  # high below open/close
        {"low": 1e6},  # low above open/close
        {"close": 0.0},  # non-positive price
        {"open": -1.0},
        {"volume": -5.0},
        {"volume": np.nan},
    ],
)
def test_impossible_bars_rejected(corrupt: dict[str, float]) -> None:
    df = make_bars(10)
    for col, value in corrupt.items():
        df.loc[5, col] = value
    r = _clean(df)
    assert r.stats.invalid_ohlc == 1 and r.stats.rows_out == 9


def test_rounding_noise_is_not_an_invalid_bar() -> None:
    df = make_bars(10)
    df.loc[5, "high"] = max(df.loc[5, "open"], df.loc[5, "close"]) * (1 - 1e-9)
    assert _clean(df).stats.invalid_ohlc == 0


def test_bars_after_cutoff_rejected() -> None:
    df = make_bars(10, start="2024-01-01")
    r = _clean(df, cutoff=date(2024, 1, 10))
    assert r.stats.not_final == 2
    assert r.bars["date"].max() <= pd.Timestamp("2024-01-10")


def test_zero_volume_kept_and_flagged() -> None:
    df = make_bars(10)
    df.loc[4, "volume"] = 0
    r = _clean(df)
    assert r.stats.rows_out == 10 and r.stats.zero_volume == 1
    assert r.bars.loc[4, "quality_flags"] & QualityFlag.ZERO_VOLUME


def test_extreme_return_kept_and_flagged_for_equities() -> None:
    df = make_bars(10)
    df.loc[6:, ["open", "high", "low", "close"]] *= 3.0  # +110% log-return jump, then stays up
    r = _clean(df)
    assert r.stats.rows_out == 10, "extreme moves are what Module B studies: never delete them"
    assert r.stats.extreme_returns == 1
    assert r.bars.loc[6, "quality_flags"] & QualityFlag.EXTREME_RETURN


def test_extreme_return_not_flagged_for_crypto() -> None:
    df = make_bars(10, freq="D")
    df.loc[6:, ["open", "high", "low", "close"]] *= 3.0
    assert _clean(df, "crypto").stats.extreme_returns == 0


def test_long_equity_gap_flagged_not_filled() -> None:
    df = make_bars(30)  # business days
    holed = df.drop(index=range(10, 17)).reset_index(drop=True)  # 7 missing weekdays
    r = _clean(holed, max_gap_days=5)
    assert r.stats.gaps == 1 and r.stats.rows_out == 23
    assert r.bars.loc[10, "quality_flags"] & QualityFlag.AFTER_GAP
    assert r.stats.gap_ranges == [(df.loc[9, "date"].date(), df.loc[17, "date"].date())]


def test_holiday_or_weekend_is_not_a_gap() -> None:
    df = make_bars(10)
    holed = df.drop(index=[3]).reset_index(drop=True)  # one missing weekday (a holiday)
    assert _clean(holed).stats.gaps == 0


@pytest.mark.parametrize(("missing", "flagged"), [(3, 0), (8, 1)])
def test_crypto_gaps_count_calendar_days(missing: int, flagged: int) -> None:
    df = make_bars(30, freq="D")
    holed = df.drop(index=range(10, 10 + missing)).reset_index(drop=True)
    assert _clean(holed, "crypto").stats.gaps == flagged


def test_stats_record_date_range() -> None:
    r = _clean(make_bars(10, start="2024-03-01"))
    assert r.stats.first_date == date(2024, 3, 1)
    assert r.stats.last_date == r.bars["date"].iloc[-1].date()


# ---------------------------------------------------------------- properties


@st.composite
def messy_frames(draw: st.DrawFn) -> pd.DataFrame:
    n = draw(st.integers(0, 40))
    df = make_bars(max(n, 1), seed=draw(st.integers(0, 10_000))).iloc[:n].copy()
    cols = ["open", "high", "low", "close", "volume"]
    for _ in range(draw(st.integers(0, 10))):
        if n == 0:
            break
        i, col = draw(st.integers(0, n - 1)), draw(st.sampled_from(cols))
        df.loc[i, col] = draw(st.sampled_from([np.nan, 0.0, -1.0, 1e9, 1e-9]))
    if n and draw(st.booleans()):
        df = pd.concat([df, df.sample(min(3, n), random_state=0)], ignore_index=True)
    return df


@settings(max_examples=150, deadline=None)
@given(messy_frames(), st.sampled_from(["equity", "crypto"]))
def test_output_always_valid(df: pd.DataFrame, asset_type: str) -> None:
    r = _clean(df, asset_type)
    b = r.bars
    assert len(b) == r.stats.rows_out == r.stats.rows_in - r.stats.rejected - r.stats.duplicates
    assert b["date"].is_unique and b["date"].is_monotonic_increasing
    assert not b[["open", "high", "low", "close", "volume"]].isna().any().any()
    assert (b[["open", "high", "low", "close"]] > 0).all().all()
    tol = 1 - 1e-6
    assert (b["high"] >= np.maximum(b["open"], b["close"]) * tol).all()
    assert (b["low"] * tol <= np.minimum(b["open"], b["close"])).all()
    assert set(b["date"]) <= set(df["date"]), "cleaning never invents dates"
