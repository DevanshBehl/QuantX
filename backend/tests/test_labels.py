"""Labels: hand-computed cases, threshold modes, causality of τ, gaps, edge cases."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.core.constants import CLASSES
from app.data.types import QualityFlag
from app.features.labels import DOWN, LABEL_COLUMNS, SIDEWAYS, UP, make_labels
from tests.helpers import make_bars


def closes(values: list[float], start: str = "2024-01-01") -> pd.DataFrame:
    return pd.DataFrame(
        {"date": pd.date_range(start, periods=len(values), freq="B"), "close": values}
    )


def test_class_codes_follow_the_fixed_order() -> None:
    assert (DOWN, SIDEWAYS, UP) == (0, 1, 2)
    assert [CLASSES[i] for i in (DOWN, SIDEWAYS, UP)] == ["DOWN", "SIDEWAYS", "UP"]


def test_fixed_threshold_by_hand() -> None:
    b = closes([100, 101, 103, 100, 99.5, 101])
    out = make_labels(b, horizon=2, mode="fixed", fixed_threshold=0.01)
    assert list(out.columns) == list(LABEL_COLUMNS)
    # t=0: ln(103/100) = +2.96% → UP;   t=1: ln(100/101) = −0.995% → SIDEWAYS (inside ±1%)
    # t=2: ln(99.5/103) = −3.46% → DOWN; t=3: ln(101/100) = +0.995% → SIDEWAYS
    assert out["label"].iloc[:4].tolist() == [UP, SIDEWAYS, DOWN, SIDEWAYS]
    assert out["fwd_ret"].iloc[0] == pytest.approx(np.log(103 / 100))
    assert out["label"].iloc[4:].isna().all()  # future unknown
    assert out["label_end"].iloc[0] == b["date"].iloc[2]
    assert out["label_end"].iloc[4:].isna().all()


def test_small_move_is_sideways() -> None:
    out = make_labels(closes([100, 100.5, 100.2]), horizon=1, mode="fixed", fixed_threshold=0.01)
    assert out["label"].iloc[:2].tolist() == [SIDEWAYS, SIDEWAYS]


def test_vol_scaled_threshold_by_hand() -> None:
    b = make_bars(60, seed=2)
    out = make_labels(b, horizon=5, mode="vol_scaled", k=0.5)
    c = b["close"]
    t = 30
    sigma = np.log(c / c.shift(1)).iloc[t - 19 : t + 1].std()
    assert out.at[t, "tau"] == pytest.approx(0.5 * sigma * np.sqrt(5))
    assert out["tau"].iloc[:20].isna().all()  # 20 returns need 21 bars
    assert out["tau"].iloc[20:].notna().all()
    assert out["label"].iloc[:20].isna().all()  # no threshold yet → no label
    fwd, tau = out.at[t, "fwd_ret"], out.at[t, "tau"]
    expected = UP if fwd > tau else DOWN if fwd < -tau else SIDEWAYS
    assert out.at[t, "label"] == expected


def test_threshold_uses_only_the_past() -> None:
    """τ(t) is unchanged when every row after t is deleted (plan §11.3)."""
    b = make_bars(200, seed=4)
    full = make_labels(b)["tau"]
    for cut in (21, 77, 150):
        np.testing.assert_allclose(make_labels(b.iloc[:cut])["tau"], full.iloc[:cut])


def test_label_depends_on_close_at_t_plus_h_only() -> None:
    b = make_bars(100, seed=5)
    base = make_labels(b, horizon=5)
    later = b.copy()
    later.loc[41:, "close"] *= 1.5  # after t + h for t = 35
    assert make_labels(later, horizon=5).at[35, "fwd_ret"] == base.at[35, "fwd_ret"]
    moved = b.copy()
    moved.loc[40, "close"] *= 1.5  # exactly t + h
    assert make_labels(moved, horizon=5).at[35, "label"] == UP


def test_label_window_never_crosses_a_gap() -> None:
    b = make_bars(100, seed=6)
    b["quality_flags"] = 0
    b.loc[60, "quality_flags"] = int(QualityFlag.AFTER_GAP)
    out = make_labels(b, horizon=5)
    assert out["label"].iloc[55:60].isna().all()  # would reach past the gap
    assert out["label"].iloc[30:55].notna().all()
    assert out["tau"].iloc[60:80].isna().all()  # volatility warm-up restarts


@pytest.mark.parametrize("horizon", [1, 5, 10])
def test_last_h_rows_have_no_label(horizon: int) -> None:
    out = make_labels(make_bars(80, seed=8), horizon=horizon)
    assert out["label"].iloc[-horizon:].isna().all()
    assert out["label"].iloc[-horizon - 1] in (DOWN, SIDEWAYS, UP)


def test_larger_k_means_more_sideways() -> None:
    b = make_bars(600, seed=10)
    share = [(make_labels(b, k=k)["label"] == SIDEWAYS).mean() for k in (0.25, 0.5, 1.0)]
    assert share[0] < share[1] < share[2]


def test_invalid_arguments() -> None:
    b = make_bars(30)
    with pytest.raises(ValueError, match="horizon"):
        make_labels(b, horizon=0)
    with pytest.raises(ValueError, match="threshold mode"):
        make_labels(b, mode="banana")  # type: ignore[arg-type]


def test_empty_input() -> None:
    out = make_labels(make_bars(0))
    assert list(out.columns) == list(LABEL_COLUMNS) and out.empty
