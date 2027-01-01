"""GET /currencies: what amounts can be shown in, and the newest stored exchange rates."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import config
from app.api.schemas.currencies import CurrenciesOut, CurrencyOut
from app.core.config import AppConfig
from app.data.fx import BASE
from app.database.session import get_session
from app.services import fx_service

router = APIRouter(tags=["currencies"])


@router.get("/currencies", response_model=CurrenciesOut)
def list_currencies(
    session: Session = Depends(get_session),  # noqa: B008
    cfg: AppConfig = Depends(config),  # noqa: B008
) -> CurrenciesOut:
    stored = fx_service.latest(session)
    return CurrenciesOut(
        currencies=[
            CurrencyOut(code=BASE, per_usd=1, as_of=None),
            *(
                CurrencyOut(code=c, per_usd=stored[c][1], as_of=stored[c][0])
                for c in cfg.currencies
                if c in stored
            ),
        ],
        missing=[c for c in cfg.currencies if c not in stored],
    )
