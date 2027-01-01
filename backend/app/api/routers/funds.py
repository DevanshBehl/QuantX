"""GET /funds and /funds/{symbol}/backtest: index funds listed outside the US."""

from __future__ import annotations

import math

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import config
from app.api.schemas.common import Meta
from app.api.schemas.funds import (
    FundBacktestOut,
    FundEstimate,
    FundModel,
    FundOut,
    FundRuleResult,
    FundsOut,
)
from app.backtesting import fund_strategies
from app.core.config import AppConfig
from app.database.session import get_session
from app.services import funds_service, index_service

router = APIRouter(tags=["funds"])


@router.get("/funds", response_model=FundsOut)
def list_funds(
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> FundsOut:
    """Price changes (own currency) and the experimental model's probabilities
    for the next five sessions. Separate from the main model; never a trading decision."""
    found, meta, note = funds_service.estimates_or_note(session, cfg)
    out = []
    for a in funds_service.stored_funds(session, cfg):
        close = index_service.closes(session, a.symbol)
        if close.empty:
            continue
        s = index_service.summarize(close)
        e = found.get(a.symbol)
        out.append(
            FundOut(
                symbol=a.symbol,
                name=a.name,
                follows=cfg.funds[a.symbol],
                currency=a.currency,
                includes_dividends=a.symbol not in fund_strategies.PRICE_ONLY,
                **{
                    k: s[k]
                    for k in ("last_date", "last_close", "change_1d", "change_1m", "change_1y")
                },
                estimate=FundEstimate(**e) if e else None,
            )
        )
    stored = {f.symbol for f in out}
    model = None
    if meta is not None:
        held, rows = meta["calibration_holdout_metrics"], meta["calibration_rows"]["holdout"]
        model = FundModel(
            version=meta["version"],
            horizon=meta["labels"]["horizon"],
            is_reliable=meta["reliability"]["reliable"],
            cv_skill=meta["cv"]["log_loss_skill"],
            holdout_skill=held["log_loss_skill"],
            holdout_ece=held["ece"],
            holdout_start=rows["start"],
            holdout_end=rows["end"],
            holdout_rows=rows["rows"],
        )
    return FundsOut(
        meta=Meta(
            data_as_of=max((f.last_date for f in out), default=None),
            model_version=model.version if model else None,
            data_nature="model_estimate",
        ),
        funds=out,
        missing=[s for s in cfg.funds if s not in stored],
        model=model,
        note=note,
    )


@router.get("/funds/{symbol}/backtest", response_model=FundBacktestOut)
def backtest_fund(
    symbol: str,
    years: int | None = Query(None, ge=2, le=50, description="default: since 2014"),  # noqa: B008
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> FundBacktestOut:
    """Buy and hold against two moving-average rules, after costs. No model is involved."""
    asset, found = funds_service.backtest(session, cfg, symbol, years)
    hold = found["hold"]["run"].equity
    week = hold["date"].dt.to_period("W-SUN")
    last = ~week.duplicated(keep="last")
    last.iloc[0] = True  # the starting capital
    rules = []
    for rule, label in fund_strategies.RULES.items():
        run, m, gap = found[rule]["run"], found[rule]["metrics"], found[rule]["gap"]
        rules.append(
            FundRuleResult(
                rule=rule,
                label=label,
                final_value=float(run.equity["equity"].iloc[-1]),
                sharpe=m["sharpe"] if math.isfinite(m["sharpe"]) else None,
                **{k: m[k] for k in ("total_return", "cagr", "volatility", "max_drawdown")},
                trades=run.trades,
                invested=run.invested,
                costs=run.costs,
                gap=gap[0] if gap else None,
                gap_low=gap[1] if gap else None,
                gap_high=gap[2] if gap else None,
            )
        )
    end = hold["date"].iloc[-1].date()
    return FundBacktestOut(
        meta=Meta(data_as_of=end, data_nature="simulated"),
        symbol=asset.symbol,
        follows=cfg.funds[asset.symbol],
        currency=asset.currency,
        includes_dividends=asset.symbol not in fund_strategies.PRICE_ONLY,
        start=hold["date"].iloc[0].date(),
        end=end,
        initial_capital=cfg.backtest.initial_capital,
        cost_bps=cfg.costs.commission_bps + cfg.costs.slippage_bps,
        rules=rules,
        dates=[d.date() for d in hold.loc[last, "date"]],
        equity={r: found[r]["run"].equity.loc[last, "equity"].tolist() for r in found},
    )
