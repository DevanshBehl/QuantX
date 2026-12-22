"""Synthetic pump-and-dump events, for testing and evaluating the detector only (plan §12.4).

No labelled dataset of daily-bar stock manipulation exists, so the detector is measured on
**injected** events: a real price series is taken, and a pump-and-dump shape with known
parameters is written into it at a known date. The detector should flag it; on the untouched
rest of the series it should stay quiet.

Shape of one event, starting at bar `start`:

1. **Pump**: over `pump_days` bars the close rises by `run_up` in total (equal daily log steps),
   while volume is multiplied by `volume_mult`.
2. **Dump**: over the next `dump_days` bars the price gives back `retrace` of the gain, with
   volume at √volume_mult (still elevated, fading).
3. **After**: the rest of the series continues from the post-dump level (every later bar is
   scaled by the same factor), so no artificial jump appears.

Each bar keeps its own intraday shape: high and low are scaled with the close, the open
starts from the previous (modified) close level, and high ≥ max(open, close) ≥ min(open, close)
≥ low always holds.

Parameter ranges follow the plan: run-up 20–300% over 1–5 days, volume 3–20×, retracement
50–100% over 1–10 days.

**Safeguards.** Injected series use the `SYN_` symbol prefix and every event is recorded with
`label_source = "synthetic"`. They exist only offline, inside tests and evaluation scripts, and
are never stored next to real data or reported as real manipulation.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Final

import numpy as np
import pandas as pd

from app.core.constants import SYNTHETIC_PREFIX

LABEL_SOURCE: Final = "synthetic"
RANGES: Final[dict[str, tuple[float, float]]] = {
    "run_up": (0.20, 3.00),
    "volume_mult": (3.0, 20.0),
    "retrace": (0.50, 1.00),
}
DAY_RANGES: Final[dict[str, tuple[int, int]]] = {"pump_days": (1, 5), "dump_days": (1, 10)}


@dataclass(frozen=True)
class PumpDump:
    run_up: float  # total pump gain, e.g. 0.5 = +50%
    pump_days: int
    volume_mult: float
    retrace: float  # share of the gain given back, 0.5–1.0
    dump_days: int

    def __post_init__(self) -> None:
        if self.run_up <= 0 or self.pump_days < 1 or self.dump_days < 1:
            raise ValueError("run_up must be > 0 and pump_days, dump_days ≥ 1")
        if not 0 <= self.retrace <= 1 or self.volume_mult < 1:
            raise ValueError("retrace must be in [0, 1] and volume_mult ≥ 1")

    @property
    def length(self) -> int:
        return self.pump_days + self.dump_days


def sample_event(rng: np.random.Generator) -> PumpDump:
    """Random parameters within the plan's ranges (run-up and volume log-uniform)."""
    lo, hi = RANGES["run_up"]
    vlo, vhi = RANGES["volume_mult"]
    return PumpDump(
        run_up=float(np.exp(rng.uniform(np.log(lo), np.log(hi)))),
        pump_days=int(rng.integers(DAY_RANGES["pump_days"][0], DAY_RANGES["pump_days"][1] + 1)),
        volume_mult=float(np.exp(rng.uniform(np.log(vlo), np.log(vhi)))),
        retrace=float(rng.uniform(*RANGES["retrace"])),
        dump_days=int(rng.integers(DAY_RANGES["dump_days"][0], DAY_RANGES["dump_days"][1] + 1)),
    )


def price_factors(event: PumpDump, n_after: int) -> np.ndarray:
    """Multiplier on the original close for the event bars and every bar after them."""
    pump = np.linspace(0, np.log1p(event.run_up), event.pump_days + 1)[1:]
    peak = np.log1p(event.run_up)
    end = np.log1p(event.run_up * (1 - event.retrace))
    dump = np.linspace(peak, end, event.dump_days + 1)[1:]
    return np.exp(np.concatenate([pump, dump, np.full(n_after, end)]))


def inject(bars: pd.DataFrame, start: int, event: PumpDump) -> pd.DataFrame:
    """A copy of `bars` (one asset, sorted, positional index) with the event starting at
    position `start`. Bars before `start` are unchanged."""
    n = len(bars)
    if not 1 <= start <= n - event.length:
        raise ValueError("the event must start after the first bar and fit inside the series")
    out = bars.copy().reset_index(drop=True)
    f = np.ones(n)
    f[start:] = price_factors(event, n - start - event.length)
    prev = np.r_[1.0, f[:-1]]  # factor of the previous bar: where today's open starts

    close = out["close"].to_numpy() * f
    open_ = out["open"].to_numpy() * prev
    high = np.maximum(np.maximum(out["high"].to_numpy() * np.maximum(f, prev), open_), close)
    low = np.minimum(np.minimum(out["low"].to_numpy() * np.minimum(f, prev), open_), close)
    out["open"], out["high"], out["low"], out["close"] = open_, high, low, close

    vol = out["volume"].to_numpy(dtype="float64").copy()
    pump_end = start + event.pump_days
    vol[start:pump_end] *= event.volume_mult
    vol[pump_end : pump_end + event.dump_days] *= np.sqrt(event.volume_mult)
    out["volume"] = np.round(vol)
    return out


def synthetic_symbol(symbol: str, n: int) -> str:
    return f"{SYNTHETIC_PREFIX}{symbol}_{n}"


def make_events(
    bars: dict[str, pd.DataFrame],
    per_asset: int = 3,
    seed: int = 0,
    warm_up: int = 130,
    spacing: int = 60,
) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    """For every asset, `per_asset` synthetic copies, each with one event at a random date.

    The event starts after `warm_up` bars (so every baseline is filled) and at least `spacing`
    bars before the end (so the dump and its aftermath are visible). Returns the synthetic
    series by SYN_ symbol and a table describing every event.
    """
    rng = np.random.default_rng(seed)
    series: dict[str, pd.DataFrame] = {}
    records: list[dict[str, Any]] = []
    for symbol, b in sorted(bars.items()):
        b = b.sort_values("date").reset_index(drop=True)
        if len(b) < warm_up + spacing + 20:
            continue
        for i in range(per_asset):
            event = sample_event(rng)
            start = int(rng.integers(warm_up, len(b) - spacing - event.length))
            name = synthetic_symbol(symbol, i)
            series[name] = inject(b, start, event)
            records.append(
                {
                    "symbol": name,
                    "source_symbol": symbol,
                    "start": start,
                    "start_date": b["date"].iloc[start],
                    "peak_date": b["date"].iloc[start + event.pump_days - 1],
                    "end_date": b["date"].iloc[start + event.length - 1],
                    "label_source": LABEL_SOURCE,
                    **asdict(event),
                }
            )
    return series, pd.DataFrame(records)
