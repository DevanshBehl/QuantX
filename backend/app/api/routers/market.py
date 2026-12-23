"""GET /market/{symbol}/ohlcv (#6) and GET /analysis/{symbol}/indicators (#7)."""

from __future__ import annotations

import math
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.schemas.common import Meta
from app.api.schemas.market import Bar, IndicatorsOut, OhlcvOut
from app.core.exceptions import InvalidParameter
from app.database.session import get_session
from app.features.indicators import compute_indicators
from app.risk.measures import drawdown, rolling_vol
from app.services.market_data import asset_bars, check_range, in_range, per_segment

router = APIRouter(tags=["market"])

# indicator group (query value) → output series
INDICATOR_GROUPS = {
    "rsi": ("rsi_14",),
    "macd": ("macd", "macd_signal", "macd_hist"),
    "ema": ("ema_12", "ema_26"),
    "sma": ("sma_20", "sma_50"),
    "bb": ("bb_upper", "bb_mid", "bb_lower"),
    "atr": ("atr_14",),
    # risk views (opt-in): annualized volatility and drawdown from the running high
    "hv": ("hv_20", "hv_60"),
    "drawdown": ("drawdown",),
}
DEFAULT_INDICATORS = "rsi,macd,ema,sma,bb,atr"


def _clean(v: float) -> float | None:
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v)


@router.get("/market/{symbol}/ohlcv", response_model=OhlcvOut)
def ohlcv(
    symbol: str,
    start: date | None = None,
    end: date | None = None,
    limit: int = Query(5000, ge=1, le=5000),  # noqa: B008
    session: Session = Depends(get_session),  # noqa: B008
) -> OhlcvOut:
    """Stored daily bars (the newest `limit` within the range), oldest first."""
    check_range(start, end)
    asset, bars = asset_bars(session, symbol)
    rows = in_range(bars, start, end).tail(limit)
    as_of = bars["date"].max().date() if len(bars) else None
    return OhlcvOut(
        meta=Meta(data_as_of=as_of, data_nature="historical"),
        symbol=asset.symbol,
        bars=[
            Bar(date=d.date(), open=o, high=h, low=lo, close=c, volume=v)
            for d, o, h, lo, c, v in rows[
                ["date", "open", "high", "low", "close", "volume"]
            ].itertuples(index=False)
        ],
    )


@router.get("/analysis/{symbol}/indicators", response_model=IndicatorsOut)
def indicators(
    symbol: str,
    start: date | None = None,
    end: date | None = None,
    indicators: str = DEFAULT_INDICATORS,
    session: Session = Depends(get_session),  # noqa: B008
) -> IndicatorsOut:
    """Technical indicators, computed on the full history (so the warm-up is correct) and then
    cut to the range. Each gap-free segment is computed separately."""
    check_range(start, end)
    wanted = [w.strip().lower() for w in indicators.split(",") if w.strip()]
    unknown = sorted(set(wanted) - set(INDICATOR_GROUPS))
    if unknown or not wanted:
        raise InvalidParameter(
            f"Unknown indicators: {unknown or 'none given'}.",
            {"allowed": list(INDICATOR_GROUPS)},
        )
    asset, bars = asset_bars(session, symbol)
    values = per_segment(bars, compute_indicators)
    kind = asset.asset_type
    values["hv_20"] = per_segment(bars, lambda b: rolling_vol(b["close"], 20, kind).to_frame())
    values["hv_60"] = per_segment(bars, lambda b: rolling_vol(b["close"], 60, kind).to_frame())
    values["drawdown"] = drawdown(bars["close"].to_numpy())  # over all stored history
    frame = in_range(bars[["date"]].join(values), start, end)
    series: dict[str, list[object]] = {"date": [d.date() for d in frame["date"]]}
    for group in wanted:
        for col in INDICATOR_GROUPS[group]:
            series[col] = [_clean(v) for v in frame[col]]
    return IndicatorsOut(
        meta=Meta(data_as_of=bars["date"].max().date(), data_nature="historical"),
        symbol=asset.symbol,
        series=series,
    )
