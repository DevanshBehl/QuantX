"""Expected h-day return from calibrated probabilities (plan §14.2).

    E[r] = σ_t·√h · (p_up · μ_up + p_down · μ_down + p_side · μ_side)

μ_k is the average forward return of class-k rows, measured in units of σ·√h (the same
volatility the labels use: τ = k·σ20·√h, so σ·√h = τ / k). Working in volatility units lets one
pooled set of μ serve a calm utility and a volatile crypto coin: the current σ_t turns them
back into a return. Returns are log returns over the horizon.

μ is estimated on rows the model did not train on: the calibration split for the deployed
engine, the training split when thresholds are being chosen on validation data (D35).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd

from app.core.constants import CLASSES


@dataclass(frozen=True)
class ClassReturns:
    """μ per class (DOWN, SIDEWAYS, UP order), in units of σ·√h."""

    mu: tuple[float, float, float]
    rows: int
    estimated_on: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "mu": dict(zip(CLASSES, self.mu, strict=True)),
            "rows": self.rows,
            "estimated_on": self.estimated_on,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClassReturns:
        return cls(tuple(float(d["mu"][c]) for c in CLASSES), int(d["rows"]), d["estimated_on"])  # type: ignore[arg-type]


def vol_scale(tau: pd.Series | np.ndarray | float, k: float) -> npt.NDArray[np.float64]:
    """σ·√h from the label threshold τ = k·σ·√h."""
    return np.asarray(tau, dtype="float64") / k


def estimate_class_returns(rows: pd.DataFrame, k: float, name: str) -> ClassReturns:
    """μ per class from labelled rows (columns label, fwd_ret, tau)."""
    use = rows.loc[rows["label"].notna() & (rows["tau"] > 0)]
    if use.empty:
        raise ValueError("no labelled rows to estimate class returns from")
    z = use["fwd_ret"].to_numpy() / vol_scale(use["tau"], k)
    labels = use["label"].to_numpy().astype(int)
    mu = []
    for c in range(len(CLASSES)):
        sel = labels == c
        if not sel.any():
            raise ValueError(f"no {CLASSES[c]} rows to estimate class returns from")
        mu.append(float(z[sel].mean()))
    return ClassReturns((mu[0], mu[1], mu[2]), len(use), name)


def expected_return(
    p: npt.ArrayLike, mu: ClassReturns, scale: npt.ArrayLike
) -> npt.NDArray[np.float64]:
    """Gross expected log return over the horizon, per row of probabilities (DOWN, SIDE, UP)."""
    probs = np.atleast_2d(np.asarray(p, dtype="float64"))
    out: npt.NDArray[np.float64] = (probs @ np.asarray(mu.mu)) * np.asarray(scale, dtype="float64")
    return out
