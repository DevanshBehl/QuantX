"""Run the decision engine over many dataset rows at once (validation, backtests)."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

from app.core.config import CostsConfig, RiskConfig
from app.data.types import QualityFlag
from app.decision.engine import Inputs, Signal, Thresholds, decide
from app.decision.expected_return import ClassReturns, vol_scale

BAD_DATA = int(QualityFlag.ZERO_VOLUME | QualityFlag.AFTER_GAP)


def data_ok(flags: pd.Series | np.ndarray) -> np.ndarray:
    """False where the bar carries a flag that makes it unfit to act on.

    EXTREME_RETURN is not one of them: a huge move can be real, and the anomaly score is what
    judges it."""
    ok: np.ndarray = (np.asarray(flags, dtype="int64") & BAD_DATA) == 0
    return ok


def make_inputs(
    rows: pd.DataFrame,
    probs: np.ndarray,
    status: Sequence[str],
    reasons: Sequence[Sequence[str]],
    model_reliable: bool,
    k: float,
    sas: pd.DataFrame | None = None,
) -> list[Inputs]:
    """Engine inputs from dataset rows (symbol, date, asset_type, close, quality_flags,
    rsi_14 on 0–1, atr_pct_14, tau, has_features) and the model output for the same rows.

    `sas`: optional frame on the same index with columns sas and category."""
    ok = data_ok(rows["quality_flags"]) & rows["has_features"].to_numpy(dtype=bool)
    scale = vol_scale(rows["tau"], k)
    close = rows["close"].to_numpy(dtype="float64")
    atr = rows["atr_pct_14"].to_numpy(dtype="float64") * close
    rsi = rows["rsi_14"].to_numpy(dtype="float64") * 100
    score = sas["sas"].to_numpy() if sas is not None else np.full(len(rows), np.nan)
    cat = sas["category"].to_numpy() if sas is not None else np.full(len(rows), None)
    out = []
    for i, (sym, day, kind) in enumerate(
        rows[["symbol", "date", "asset_type"]].itertuples(index=False)
    ):
        out.append(
            Inputs(
                symbol=sym,
                as_of=day,
                probabilities=(float(probs[i, 0]), float(probs[i, 1]), float(probs[i, 2])),
                prediction_status="OK" if status[i] == "OK" else "ABSTAIN",
                abstain_reasons=tuple(reasons[i]),
                model_reliable=model_reliable,
                data_ok=bool(ok[i]),
                sas=None if np.isnan(score[i]) else float(score[i]),
                sas_category=cat[i],
                rsi=None if np.isnan(rsi[i]) else float(rsi[i]),
                close=float(close[i]),
                atr=None if np.isnan(atr[i]) else float(atr[i]),
                vol_scale=None if np.isnan(scale[i]) else float(scale[i]),
                asset_type=kind,
            )
        )
    return out


def decide_all(
    inputs: list[Inputs], mu: ClassReturns, t: Thresholds, costs: CostsConfig, risk: RiskConfig
) -> list[Signal]:
    return [decide(x, mu, t, costs, risk) for x in inputs]
