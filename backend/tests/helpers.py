"""Deterministic synthetic bars for tests. Never used outside tests."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd


def make_bars(
    n: int = 60,
    start: str | date = "2024-01-01",
    freq: str = "B",
    seed: int = 0,
    price: float = 100.0,
) -> pd.DataFrame:
    """A valid canonical OHLCV frame: random-walk closes, consistent highs and lows."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range(start, periods=n, freq=freq)
    close = price * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    open_ = np.concatenate([[price], close[:-1]]) * np.exp(rng.normal(0, 0.002, n))
    high = np.maximum(open_, close) * (1 + rng.uniform(0, 0.01, n))
    low = np.minimum(open_, close) * (1 - rng.uniform(0, 0.01, n))
    volume = rng.integers(1_000, 100_000, n).astype(float)
    return pd.DataFrame(
        {"date": dates, "open": open_, "high": high, "low": low, "close": close, "volume": volume}
    )


def write_csv_dir(directory, frames: dict[str, pd.DataFrame]) -> None:  # type: ignore[no-untyped-def]
    directory.mkdir(parents=True, exist_ok=True)
    for symbol, df in frames.items():
        out = df.copy()
        out["date"] = pd.to_datetime(out["date"]).dt.strftime("%Y-%m-%d")
        out.to_csv(directory / f"{symbol}.csv", index=False)
