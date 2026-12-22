"""The trading decision engine: BUY / SELL / HOLD / NO TRADE for one asset on one day (plan §14).

Rules, checked in this order:

1. **Data and model.** Bad data for the day, or a model that failed the reliability rule,
   → NO TRADE.
2. **Manipulation risk.** Suspicious Activity Score ≥ 65 (HIGH / CRITICAL) → NO TRADE.
3. **Uncertainty.** The prediction abstained (any abstention reason) → NO TRADE.
4. **BUY** if all of: P(UP) ≥ θ_buy, P(UP) − P(DOWN) ≥ δ, expected net return ≥ ρ_min,
   risk/reward ≥ 1.5, and RSI ≤ 80. If only the RSI guard fails → HOLD.
5. **SELL** if all of: P(DOWN) ≥ θ_sell, P(DOWN) − P(UP) ≥ δ, expected net return of a short
   ≥ ρ_min, and RSI ≥ 20. SELL means "exit a long" (short only if the backtest allows it).
6. Otherwise **HOLD**.

**HOLD vs NO TRADE.** HOLD: the inputs are valid but the edge is too small, so keep any position
as it is. NO TRADE: the system declines to act because the inputs are unreliable or risky. Open
no new positions; existing stops stay in force.

A score of 40–64 (MODERATE) does not block a trade but halves its size and is flagged
(`MANIPULATION_CAUTION`).

Every decision carries machine-readable reason codes (REASONS) and a plain-language explanation.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Final, Literal

import numpy as np

from app.core.config import AppConfig, CostsConfig, DecisionConfig, RiskConfig
from app.decision.expected_return import ClassReturns, expected_return
from app.risk.levels import Levels, position_size_pct, trade_levels

Decision = Literal["BUY", "SELL", "HOLD", "NO_TRADE"]
DECISIONS: Final = ("BUY", "SELL", "HOLD", "NO_TRADE")

RSI_OVERBOUGHT: Final = 80.0
RSI_OVERSOLD: Final = 20.0
EPS: Final = 1e-9  # float slack for ≥ comparisons (R:R is exactly k_tp / k_sl = 1.5)

REASONS: Final = {
    # NO TRADE
    "DATA_QUALITY": "the latest bar failed a data-quality check",
    "MODEL_UNRELIABLE": "the model has not passed the reliability rule",
    "MANIPULATION_RISK": "manipulation risk is high",
    "UNCERTAIN_PREDICTION": "the model abstained",
    # BUY / SELL
    "BUY_EDGE": "every BUY condition holds",
    "SELL_EDGE": "every SELL condition holds",
    "MANIPULATION_CAUTION": "moderate manipulation risk: position size halved",
    # HOLD
    "PROBABILITY_BELOW_THRESHOLD": "the leading probability is below its threshold",
    "MARGIN_TOO_SMALL": "the gap between P(UP) and P(DOWN) is too small",
    "EXPECTED_RETURN_TOO_LOW": "the expected net return is below the minimum",
    "RISK_REWARD_TOO_LOW": "risk/reward is below the minimum",
    "RSI_OVERBOUGHT": "RSI above 80 blocks a BUY",
    "RSI_OVERSOLD": "RSI below 20 blocks a SELL",
    "NO_VOLATILITY": "no ATR or volatility estimate for the day",
}


@dataclass(frozen=True)
class Thresholds:
    theta_buy: float
    theta_sell: float
    delta: float
    rho_min: float
    sas_veto: float
    sas_caution: float
    min_rr: float

    @classmethod
    def from_config(cls, d: DecisionConfig) -> Thresholds:
        return cls(**d.model_dump())

    def replace(self, **changes: float) -> Thresholds:
        return Thresholds(**(asdict(self) | changes))


@dataclass(frozen=True)
class Inputs:
    """Everything the engine needs about one asset on one day."""

    symbol: str
    as_of: Any  # date
    probabilities: tuple[float, float, float]  # DOWN, SIDEWAYS, UP (calibrated)
    prediction_status: Literal["OK", "ABSTAIN"]
    abstain_reasons: tuple[str, ...]
    model_reliable: bool
    data_ok: bool
    sas: float | None  # Suspicious Activity Score, 0–100 (None: not scored)
    sas_category: str | None
    rsi: float | None  # 0–100
    close: float
    atr: float | None
    vol_scale: float | None  # σ·√h, see expected_return
    asset_type: str = "equity"


@dataclass
class Signal:
    symbol: str
    as_of: Any
    decision: Decision
    probabilities: dict[str, float]
    prediction_status: str
    expected_return_gross: float | None
    expected_return_net: float | None
    entry_reference_price: float
    stop_loss: float | None
    take_profit: float | None
    risk_reward: float | None
    position_size_pct: float
    manipulation_risk: dict[str, Any]
    reasons: list[str]
    explanation: str
    thresholds_used: dict[str, float]
    costs_used: dict[str, float]
    abstain_reasons: list[str] = field(default_factory=list)


def decide(
    x: Inputs,
    mu: ClassReturns,
    thresholds: Thresholds,
    costs: CostsConfig,
    risk: RiskConfig,
) -> Signal:
    """Apply the decision rules to one asset-day."""
    p_down, p_side, p_up = x.probabilities
    t = thresholds
    rt_cost = costs.round_trip(x.asset_type)
    has_vol = bool(
        x.atr and x.atr > 0 and x.vol_scale and x.vol_scale > 0 and math.isfinite(x.vol_scale)
    )
    gross = float(expected_return(x.probabilities, mu, x.vol_scale)[0]) if has_vol else None
    long_net = gross - rt_cost if gross is not None else None
    short_net = -gross - rt_cost if gross is not None else None
    long_lv = trade_levels(x.close, x.atr, risk.k_sl, risk.k_tp, "long") if has_vol else None  # type: ignore[arg-type]
    short_lv = trade_levels(x.close, x.atr, risk.k_sl, risk.k_tp, "short") if has_vol else None  # type: ignore[arg-type]
    sas = x.sas if x.sas is not None and math.isfinite(x.sas) else None
    caution = sas is not None and t.sas_caution <= sas < t.sas_veto

    def out(
        decision: Decision,
        reasons: list[str],
        net: float | None,
        lv: Levels | None,
        size: float = 0.0,
    ) -> Signal:
        sig = Signal(
            symbol=x.symbol,
            as_of=x.as_of,
            decision=decision,
            probabilities={"up": p_up, "down": p_down, "sideways": p_side},
            prediction_status=x.prediction_status,
            expected_return_gross=gross,
            expected_return_net=net,
            entry_reference_price=x.close,
            stop_loss=lv.stop_loss if lv else None,
            take_profit=lv.take_profit if lv else None,
            risk_reward=lv.risk_reward if lv else None,
            position_size_pct=size,
            manipulation_risk={"score": sas, "category": x.sas_category},
            reasons=reasons,
            explanation="",
            thresholds_used=asdict(t),
            costs_used={
                "commission_bps": costs.commission_bps,
                "slippage_bps": costs.crypto_slippage_bps
                if x.asset_type == "crypto"
                else costs.slippage_bps,
                "round_trip": rt_cost,
            },
            abstain_reasons=list(x.abstain_reasons),
        )
        sig.explanation = explain(sig, t)
        return sig

    leaning_long = p_up >= p_down
    net_lean = long_net if leaning_long else short_net
    lv_lean = long_lv if leaning_long else short_lv

    # 1. data and model
    gate = [
        r
        for r, bad in (("DATA_QUALITY", not x.data_ok), ("MODEL_UNRELIABLE", not x.model_reliable))
        if bad
    ]
    if gate:
        return out("NO_TRADE", gate, net_lean, lv_lean)
    # 2. manipulation risk
    if sas is not None and sas >= t.sas_veto:
        return out("NO_TRADE", ["MANIPULATION_RISK"], net_lean, lv_lean)
    # 3. uncertainty
    if x.prediction_status != "OK":
        return out("NO_TRADE", ["UNCERTAIN_PREDICTION"], net_lean, lv_lean)
    if not has_vol:
        return out("HOLD", ["NO_VOLATILITY"], None, None)
    assert long_lv and short_lv and long_net is not None and short_net is not None
    extra = ["MANIPULATION_CAUTION"] if caution else []

    # 4. BUY
    buy_fail = _failures(p_up, p_up - p_down, long_net, long_lv.risk_reward, t.theta_buy, t)
    if not buy_fail:
        if x.rsi is not None and x.rsi > RSI_OVERBOUGHT:
            return out("HOLD", ["RSI_OVERBOUGHT"], long_net, long_lv)
        size = position_size_pct(
            long_lv, risk.risk_per_trade, risk.max_position_pct, 0.5 if caution else 1.0
        )
        return out("BUY", ["BUY_EDGE", *extra], long_net, long_lv, size)
    # 5. SELL
    sell_fail = _failures(p_down, p_down - p_up, short_net, short_lv.risk_reward, t.theta_sell, t)
    if not sell_fail:
        if x.rsi is not None and x.rsi < RSI_OVERSOLD:
            return out("HOLD", ["RSI_OVERSOLD"], short_net, short_lv)
        return out("SELL", ["SELL_EDGE", *extra], short_net, short_lv)
    # 6. HOLD: report the checks that failed on the side the model leans to
    return out("HOLD", buy_fail if leaning_long else sell_fail, net_lean, lv_lean)


def _failures(
    p: float, margin: float, net: float, rr: float, theta: float, t: Thresholds
) -> list[str]:
    fails = []
    if p < theta - EPS:
        fails.append("PROBABILITY_BELOW_THRESHOLD")
    if margin < t.delta - EPS:
        fails.append("MARGIN_TOO_SMALL")
    if net < t.rho_min - EPS:
        fails.append("EXPECTED_RETURN_TOO_LOW")
    if rr < t.min_rr - EPS:
        fails.append("RISK_REWARD_TOO_LOW")
    return fails


def _pct(x: float | None, signed: bool = True) -> str:
    if x is None or not math.isfinite(x):
        return "n/a"
    return f"{100 * x:+.2f}%" if signed else f"{100 * x:.2f}%"


def explain(s: Signal, t: Thresholds) -> str:
    """One paragraph in the style of plan §14.4."""
    p = s.probabilities
    head = s.decision.replace("_", " ")
    rt = s.costs_used["round_trip"]
    risk = s.manipulation_risk
    risk_text = (
        f"Manipulation risk is {str(risk['category']).lower()} (score {risk['score']:.0f})."
        if risk["score"] is not None
        else "Manipulation risk could not be scored."
    )
    probs = f"P(UP) = {p['up']:.2f}, P(DOWN) = {p['down']:.2f}, P(SIDEWAYS) = {p['sideways']:.2f}"
    net = (
        f"Expected net return over the horizon is {_pct(s.expected_return_net)} after "
        f"{rt * 1e4:.0f} bps round-trip costs."
    )
    first = s.reasons[0]
    if first == "DATA_QUALITY":
        body = "the latest bar failed a data-quality check, so no position is opened."
    elif first == "MODEL_UNRELIABLE":
        body = (
            "the model has not passed the reliability rule (calibration error, skill over "
            "climatology, reliability curves), so its probabilities are not acted on."
        )
    elif first == "MANIPULATION_RISK":
        body = (
            f"the Suspicious Activity Score is {risk['score']:.0f} (≥ {t.sas_veto:.0f}); "
            "the system does not trade into a possible manipulation episode."
        )
    elif first == "UNCERTAIN_PREDICTION":
        why = ", ".join(r.lower().replace("_", " ") for r in s.abstain_reasons) or "uncertainty"
        body = f"the model abstained ({why})."
    elif first == "NO_VOLATILITY":
        body = "no volatility estimate is available, so stops and returns cannot be set."
    elif s.decision == "BUY":
        body = (
            f"calibrated P(UP) = {p['up']:.2f} ≥ {t.theta_buy:.2f} with a margin of "
            f"{p['up'] - p['down']:.2f} over P(DOWN). {net} Stop {s.stop_loss:.4g}, target "
            f"{s.take_profit:.4g} (risk/reward {s.risk_reward:.1f}); size "
            f"{100 * s.position_size_pct:.1f}% of equity."
        )
    elif s.decision == "SELL":
        body = (
            f"calibrated P(DOWN) = {p['down']:.2f} ≥ {t.theta_sell:.2f} with a margin of "
            f"{p['down'] - p['up']:.2f} over P(UP). {net} Exit any long position."
        )
    else:
        details = {
            "PROBABILITY_BELOW_THRESHOLD": (
                f"the leading probability is below the {t.theta_buy:.2f} threshold"
                if p["up"] >= p["down"]
                else f"the leading probability is below the {t.theta_sell:.2f} threshold"
            ),
            "MARGIN_TOO_SMALL": f"P(UP) − P(DOWN) = {p['up'] - p['down']:+.2f} is inside "
            f"±{t.delta:.2f}",
            "EXPECTED_RETURN_TOO_LOW": f"the expected net return is below the "
            f"{_pct(t.rho_min, False)} minimum",
            "RISK_REWARD_TOO_LOW": f"risk/reward is below {t.min_rr:.1f}",
            "RSI_OVERBOUGHT": "RSI is above 80 (overbought guard)",
            "RSI_OVERSOLD": "RSI is below 20 (oversold guard)",
        }
        body = "; ".join(details[r] for r in s.reasons if r in details) + f". {net}"
        body += " No trade is forced when the edge is insufficient."
    caution = (
        " Position size is halved because manipulation risk is moderate."
        if "MANIPULATION_CAUTION" in s.reasons
        else ""
    )
    return f"{head}: {body} {probs}. {risk_text}{caution}"


def decide_config(
    x: Inputs, mu: ClassReturns, cfg: AppConfig, thresholds: Thresholds | None = None
) -> Signal:
    """`decide` with every setting taken from the app config."""
    return decide(x, mu, thresholds or Thresholds.from_config(cfg.decision), cfg.costs, cfg.risk)


def decision_counts(signals: list[Signal]) -> dict[str, int]:
    values, counts = np.unique([s.decision for s in signals], return_counts=True)
    found = dict(zip(values.tolist(), counts.tolist(), strict=True))
    return {d: int(found.get(d, 0)) for d in DECISIONS}
