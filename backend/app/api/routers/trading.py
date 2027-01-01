"""GET /predictions/{symbol} (#10), /signals/{symbol} (#14), /signals (#15),
/risk/{symbol} (#16), POST /risk/portfolio (#17)."""

from __future__ import annotations

import math
from datetime import date
from typing import Any, Literal

import pandas as pd
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import config
from app.api.schemas.common import Meta
from app.api.schemas.trading import (
    PortfolioIn,
    PortfolioOut,
    PredictionOut,
    RiskOut,
    SignalOut,
    SignalsOut,
)
from app.core.config import AppConfig
from app.core.exceptions import InsufficientData
from app.data.provider import normalize_symbol
from app.database.repositories.market import get_tradable_asset, load_bars
from app.database.session import get_session
from app.decision.engine import Signal, Thresholds, decision_counts
from app.features.indicators import atr
from app.manipulation.scoring import DETECTOR_VERSION
from app.risk.levels import trade_levels
from app.risk.measures import historical_vol, max_drawdown, shares_for
from app.risk.portfolio import Holding, overview
from app.services import fx_service, live_service

router = APIRouter(tags=["trading"])
HOME_CURRENCY = "USD"
RISK_NOTE = (
    "A high predicted probability does not guarantee profit. Stops can gap through (fills at "
    "next open may be worse than the stop price)."
)


def _meta(as_of: date | None, version: str | None, nature: str = "model_estimate") -> Meta:
    return Meta(
        data_as_of=as_of,
        model_version=version,
        detector_version=DETECTOR_VERSION,
        data_nature=nature,
    )


# ---------------------------------------------------------------- predictions and signals


@router.get("/predictions/{symbol}", response_model=PredictionOut)
def get_prediction(
    symbol: str,
    horizon: int | None = Query(None, ge=1, le=20),  # noqa: B008
    as_of: date | None = None,
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> PredictionOut:
    """Calibrated UP / DOWN / SIDEWAYS probabilities from the active model, for the newest day
    with complete features (or the newest on or before `as_of`)."""
    p = live_service.prediction(session, cfg, symbol, horizon, as_of)
    return PredictionOut(**p, meta=_meta(p["as_of"], p["model_version"]))


def _signal_out(sig: Signal, pred: dict[str, Any]) -> SignalOut:
    return SignalOut(
        symbol=sig.symbol,
        as_of=pred["as_of"],
        decision=sig.decision,
        probabilities=sig.probabilities,
        prediction_status=sig.prediction_status,
        abstain_reasons=sig.abstain_reasons,
        expected_return_gross=sig.expected_return_gross,
        expected_return_net=sig.expected_return_net,
        entry_reference_price=sig.entry_reference_price,
        stop_loss=sig.stop_loss,
        take_profit=sig.take_profit,
        risk_reward=sig.risk_reward,
        position_size_pct=sig.position_size_pct,
        manipulation_risk=sig.manipulation_risk,
        reasons=sig.reasons,
        explanation=sig.explanation,
        thresholds_used=sig.thresholds_used,
        costs_used=sig.costs_used,
        model_version=pred["model_version"],
        is_model_reliable=pred["is_model_reliable"],
        in_sample=pred["in_sample"],
        change_1d=pred["change_1d"],
        change_5d=pred["change_5d"],
        meta=_meta(pred["as_of"], pred["model_version"]),
    )


# Declared before /signals/{symbol}.
@router.get("/signals", response_model=SignalsOut)
def list_signals(
    decision: Literal["BUY", "SELL", "HOLD", "NO_TRADE"] | None = None,
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> SignalsOut:
    """The latest signal for every asset (the scanner), optionally one decision only."""
    pairs = live_service.signals(session, cfg)
    shown = [_signal_out(s, p) for s, p in pairs if decision is None or s.decision == decision]
    return SignalsOut(
        meta=_meta(max(p["as_of"] for _, p in pairs), pairs[0][1]["model_version"]),
        counts=decision_counts([s for s, _ in pairs]),
        signals=shown,
    )


@router.get("/signals/{symbol}", response_model=SignalOut)
def get_signal(
    symbol: str,
    as_of: date | None = None,
    theta_buy: float | None = Query(None, ge=0, le=1),  # noqa: B008
    theta_sell: float | None = Query(None, ge=0, le=1),  # noqa: B008
    delta: float | None = Query(None, ge=0, le=1),  # noqa: B008
    rho_min: float | None = Query(None, ge=-1, le=1),  # noqa: B008
    sas_veto: float | None = Query(None, ge=0, le=100),  # noqa: B008
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> SignalOut:
    """BUY / SELL / HOLD / NO TRADE for one asset, with reasons and an explanation. Threshold
    overrides are for exploration only; the frozen values are in the config."""
    overrides = {
        k: v
        for k, v in {
            "theta_buy": theta_buy,
            "theta_sell": theta_sell,
            "delta": delta,
            "rho_min": rho_min,
            "sas_veto": sas_veto,
        }.items()
        if v is not None
    }
    t = Thresholds.from_config(cfg.decision).replace(**overrides)
    sig, pred = live_service.signals(session, cfg, symbol, as_of, t)[0]
    return _signal_out(sig, pred)


# ---------------------------------------------------------------- risk


@router.get("/risk/{symbol}", response_model=RiskOut)
def get_risk(
    symbol: str,
    equity: float = Query(100_000, gt=0),  # noqa: B008
    risk_per_trade: float = Query(0.01, ge=0.001, le=0.05),  # noqa: B008
    k_sl: float = Query(2.0, gt=0, le=10),  # noqa: B008
    k_tp: float = Query(3.0, gt=0, le=20),  # noqa: B008
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> RiskOut:
    """Stop, target and position size for a long entry at the last close. Prices only; the
    model's probabilities play no part. `equity` is in the asset's own currency."""
    asset = get_tradable_asset(session, normalize_symbol(symbol))
    bars = load_bars(session, asset.symbol)
    if len(bars) < 15:
        raise InsufficientData("ATR(14) needs at least 15 bars.", {"bars": len(bars)})
    a = float(atr(bars["high"], bars["low"], bars["close"], 14).iloc[-1])
    entry = float(bars["close"].iloc[-1])
    if not (math.isfinite(a) and a > 0):
        raise InsufficientData("ATR is zero or unavailable for this asset.")
    lv = trade_levels(entry, a, k_sl, k_tp)
    fractional = asset.asset_type == "crypto"
    shares = shares_for(
        equity, entry, lv.stop_loss, risk_per_trade, cfg.risk.max_position_pct, fractional
    )
    hv20, hv60 = (historical_vol(bars["close"], n, asset.asset_type) for n in (20, 60))
    return RiskOut(
        symbol=asset.symbol,
        currency=asset.currency or HOME_CURRENCY,
        as_of=bars["date"].iloc[-1].date(),
        atr=a,
        hv_20=hv20 if math.isfinite(hv20) else None,
        hv_60=hv60 if math.isfinite(hv60) else None,
        entry_ref=entry,
        stop_loss=lv.stop_loss,
        take_profit=lv.take_profit,
        risk_reward=lv.risk_reward,
        shares=shares,
        position_value=shares * entry,
        position_pct=shares * entry / equity,
        risk_amount=shares * (entry - lv.stop_loss),
        max_drawdown_hist=max_drawdown(bars["close"]),
        note=RISK_NOTE,
        meta=_meta(bars["date"].iloc[-1].date(), None, "historical"),
    )


@router.post("/risk/portfolio", response_model=PortfolioOut)
def portfolio(
    body: PortfolioIn,
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> PortfolioOut:
    """Exposure, cash, open risk to stops, volatility, drawdown and limit breaches for a set of
    positions valued at the latest closes. `equity` is the total account value. Positions in other
    currencies are converted at stored exchange rates."""
    holdings = []
    currencies: dict[str, str] = {}
    for p in body.positions:
        held = get_tradable_asset(session, normalize_symbol(p.symbol))
        currencies[held.symbol] = held.currency or HOME_CURRENCY
        bars = load_bars(session, held.symbol)
        if bars.empty:
            raise InsufficientData(f"No stored bars for {p.symbol}.")
        holdings.append(Holding(p.symbol, p.quantity, p.entry_price, bars, currencies[held.symbol]))
    shared = set(currencies.values())
    if body.currency is not None:
        currency = fx_service.check_currency(cfg, body.currency)
    else:
        currency = shared.pop() if len(shared) == 1 else HOME_CURRENCY
    stored = fx_service.latest(session)
    used = {c for h in holdings if h.currency != currency for c in (h.currency, currency)}
    fx_as_of = min((stored[c][0] for c in used if c in stored), default=None)
    for h in holdings:
        if h.currency != currency:
            own = str(h.currency)
            h.fx = fx_service.conversion(session, own, currency, h.bars["date"])
            # today's value uses the same, newest rate for every holding
            newest = pd.DatetimeIndex([pd.Timestamp(fx_as_of)])
            h.rate = float(fx_service.conversion(session, own, currency, newest).iloc[0])
    o = overview(body.equity, holdings, cfg.risk)
    as_of = max((h.bars["date"].iloc[-1].date() for h in holdings), default=None)
    return PortfolioOut(
        **o.__dict__,
        currency=currency,
        fx_as_of=fx_as_of,
        meta=_meta(as_of, None, "historical"),
    )
