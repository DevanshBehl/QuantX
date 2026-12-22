"""Statistical honesty checks for a backtest (plan §16.3).

* **Block-bootstrap 95% CI for the Sharpe ratio**: resample the daily returns in 20-day
  blocks (keeping short-range dependence), recompute the Sharpe 1,000 times.
* **Lo (2002) standard error**: SE(SR) = √((1 + SR²/2) / T) for the per-period Sharpe SR over
  T periods (i.i.d. returns), annualized like the Sharpe itself.
* **Deflated Sharpe Ratio** (Bailey & López de Prado, 2014): the probability that the true
  Sharpe exceeds the best one expected by luck after N trials,

      SR₀ = √V · ((1 − γ) Φ⁻¹(1 − 1/N) + γ Φ⁻¹(1 − 1/(N e)))
      DSR = Φ( (SR − SR₀) √(T − 1) / √(1 − skew·SR + (kurt − 1)/4 · SR²) )

  with per-period Sharpes, γ the Euler–Mascheroni constant, skew and (non-excess) kurtosis of
  the returns, and V the variance of the Sharpe across trials. Without the trials' Sharpes, V
  defaults to the estimation variance (1 + SR²/2)/T.
* **Random-signal baseline**: the same number of BUY signals per asset on random days,
  100 seeds; where does the strategy rank?
* **Cost sensitivity**: rerun at 0, 10, 25 and 50 bps per side.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats as sps

EULER_GAMMA = 0.5772156649015329
BLOCK = 20
N_BOOT = 1_000
COST_LEVELS_BPS = (0, 10, 25, 50)
RANDOM_SEEDS = 100


def daily_returns(equity: pd.Series | np.ndarray) -> np.ndarray:
    e = np.asarray(equity, dtype="float64")
    out: np.ndarray = e[1:] / e[:-1] - 1
    return out


def _sr(r: np.ndarray) -> float:
    sd = r.std(ddof=1)
    return float(r.mean() / sd) if sd > 0 else float("nan")


def bootstrap_sharpe_ci(
    r: np.ndarray, ppy: float, n_boot: int = N_BOOT, block: int = BLOCK, seed: int = 0
) -> tuple[float, float]:
    """95% interval of the annualized Sharpe by moving-block bootstrap."""
    r = np.asarray(r, dtype="float64")
    n = len(r)
    if n < 2 * block:
        return float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    n_blocks = math.ceil(n / block)
    starts = rng.integers(0, n - block + 1, size=(n_boot, n_blocks))
    idx = (starts[:, :, None] + np.arange(block)).reshape(n_boot, -1)[:, :n]
    sample = r[idx]
    sd = sample.std(axis=1, ddof=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        srs = np.where(sd > 0, sample.mean(axis=1) / sd, np.nan) * math.sqrt(ppy)
    if not np.isfinite(srs).any():  # e.g. a flat equity curve: no volatility, no Sharpe
        return float("nan"), float("nan")
    lo, hi = np.nanpercentile(srs, [2.5, 97.5])
    return float(lo), float(hi)


def lo_standard_error(r: np.ndarray, ppy: float) -> float:
    sr = _sr(np.asarray(r, dtype="float64"))
    t = len(r)
    if not math.isfinite(sr) or t < 2:
        return float("nan")
    return math.sqrt((1 + 0.5 * sr**2) / t) * math.sqrt(ppy)


def deflated_sharpe(r: np.ndarray, n_trials: int, sr_variance: float | None = None) -> float:
    """Probability (0–1) that the true Sharpe beats the luckiest of `n_trials` (per-period)."""
    r = np.asarray(r, dtype="float64")
    t = len(r)
    sr = _sr(r)
    if not math.isfinite(sr) or t < 3:
        return float("nan")
    v = sr_variance if sr_variance is not None else (1 + 0.5 * sr**2) / t
    n = max(int(n_trials), 1)
    if n == 1:
        sr0 = 0.0
    else:
        sr0 = math.sqrt(v) * (
            (1 - EULER_GAMMA) * sps.norm.ppf(1 - 1 / n)
            + EULER_GAMMA * sps.norm.ppf(1 - 1 / (n * math.e))
        )
    skew = float(sps.skew(r))
    kurt = float(sps.kurtosis(r, fisher=False))
    denom = 1 - skew * sr + (kurt - 1) / 4 * sr**2
    if denom <= 0:
        return float("nan")
    return float(sps.norm.cdf((sr - sr0) * math.sqrt(t - 1) / math.sqrt(denom)))


def random_signals(signals: pd.DataFrame, candidates: pd.DataFrame, seed: int) -> pd.DataFrame:
    """As many BUY signals per asset as `signals` has, on random candidate days of that asset.

    `candidates`: symbol, date rows the strategy could have traded on."""
    rng = np.random.default_rng(seed)
    buys = signals.loc[signals["decision"] == "BUY"].groupby("symbol").size()
    parts = []
    for sym, n in buys.items():
        days = candidates.loc[candidates["symbol"] == sym, "date"].to_numpy()
        if len(days) == 0:
            continue
        pick = rng.choice(days, size=min(int(n), len(days)), replace=False)
        parts.append(pd.DataFrame({"symbol": sym, "date": pick, "decision": "BUY"}))
    if not parts:
        return pd.DataFrame(columns=["symbol", "date", "decision"])
    return pd.concat(parts, ignore_index=True).sort_values(["date", "symbol"])


def random_baseline(
    run: Callable[[pd.DataFrame], dict[str, float]],
    signals: pd.DataFrame,
    candidates: pd.DataFrame,
    strategy: dict[str, float],
    seeds: int = RANDOM_SEEDS,
) -> dict[str, Any]:
    """Run `seeds` random-signal strategies; report their spread and the strategy's rank."""
    rows = [run(random_signals(signals, candidates, s)) for s in range(seeds)]
    out: dict[str, Any] = {"seeds": seeds}
    for key in ("total_return", "sharpe"):
        vals = np.array([r[key] for r in rows], dtype="float64")
        vals = vals[np.isfinite(vals)]
        mine = strategy.get(key, float("nan"))
        out[key] = {
            "median": float(np.median(vals)) if len(vals) else float("nan"),
            "p05": float(np.percentile(vals, 5)) if len(vals) else float("nan"),
            "p95": float(np.percentile(vals, 95)) if len(vals) else float("nan"),
            "strategy": mine,
            # share of random runs the strategy beats (0.5 = no better than chance)
            "strategy_percentile": float((vals < mine).mean())
            if len(vals) and math.isfinite(mine)
            else float("nan"),
        }
    return out
