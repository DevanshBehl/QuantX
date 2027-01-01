"""Which daily bars are final.

During trading hours Yahoo returns a bar for *today* that is still changing: its close is just
the latest trade and its volume is partial. Storing it as a finished day would plant wrong
values in the history (and a later "re-ingest" would silently change them). So a bar is only
accepted once its session has closed, judged in the *exchange's* time zone. The user's local
date is irrelevant: at 01:30 in India on the 18th, New York is still trading the 17th.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.data.types import AssetType

DEFAULT_EXCHANGE_TZ = "America/New_York"
# Listings the main models were built on: US exchanges, and crypto (Yahoo dates it in UTC). Assets
# listed anywhere else ("global") are kept apart from them.
HOME_TIMEZONES = (DEFAULT_EXCHANGE_TZ, "UTC")
# US cash markets close at 16:00; Yahoo may still revise the bar for a while after the close.
FINAL_AFTER = time(18, 0)


def is_global(exchange_tz: str | None) -> bool:
    """Listed outside the US. Such a market closes before New York does on the same date, so
    same-date US prices are not known yet at its close. An unknown time zone counts as US."""
    return exchange_tz is not None and exchange_tz not in HOME_TIMEZONES


def last_complete_session(
    asset_type: AssetType, exchange_tz: str | None, now: datetime | None = None
) -> date:
    """The latest bar date that can be treated as final at moment `now`."""
    now = now or datetime.now(UTC)
    if asset_type == "crypto":  # 24/7; Yahoo's daily crypto bars are UTC days
        return now.astimezone(UTC).date() - timedelta(days=1)
    try:
        tz = ZoneInfo(exchange_tz or DEFAULT_EXCHANGE_TZ)
    except (ZoneInfoNotFoundError, ValueError):
        tz = ZoneInfo(DEFAULT_EXCHANGE_TZ)
    local = now.astimezone(tz)
    return local.date() if local.time() >= FINAL_AFTER else local.date() - timedelta(days=1)
