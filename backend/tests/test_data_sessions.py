from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from app.data.sessions import last_complete_session


@pytest.mark.parametrize(
    ("now_utc", "expected"),
    [
        (datetime(2026, 12, 17, 20, 27), date(2026, 12, 16)),  # 15:27 New York: still trading
        (datetime(2026, 12, 17, 23, 1), date(2026, 12, 17)),  # 18:01 New York: final
        (datetime(2026, 12, 18, 4, 0), date(2026, 12, 17)),  # next morning in Asia, same answer
    ],
)
def test_equity_session_judged_in_exchange_time(now_utc: datetime, expected: date) -> None:
    now = now_utc.replace(tzinfo=UTC)
    assert last_complete_session("equity", "America/New_York", now) == expected


def test_crypto_uses_utc_days() -> None:
    now = datetime(2026, 12, 18, 0, 30, tzinfo=UTC)
    assert last_complete_session("crypto", None, now) == date(2026, 12, 17)


def test_unknown_timezone_falls_back_to_new_york() -> None:
    now = datetime(2026, 12, 17, 20, 0, tzinfo=UTC)
    assert last_complete_session("etf", "Mars/Olympus", now) == date(2026, 12, 16)
    assert last_complete_session("etf", None, now) == date(2026, 12, 16)


def test_other_exchanges_use_their_own_clock() -> None:
    now = datetime(2026, 12, 17, 10, 0, tzinfo=UTC)  # 19:00 in Tokyo: Tokyo's day is final
    assert last_complete_session("equity", "Asia/Tokyo", now) == date(2026, 12, 17)
