"""Exchange rates: units of a currency per US dollar, one per weekday.

Two faults in Yahoo's daily rates are handled here (decision D67):

* **Dates are one day late.** A bar dated D holds the rate at the end of the weekday before D.
  Against US-listed currency funds (FXE, FXB, FXY), daily changes correlate 0.71-0.94 when the
  rates are moved back one bar and at most 0.22 when they are not; Brexit (Friday 24 June 2016)
  appears on the Monday. Each rate is therefore stored under the previous bar's date.
* **Single wrong days.** USD/INR jumps 5% up and back twice in January 2012. A rate more than
  GLITCH away from the median of the five days around it is dropped. A lasting jump passes, and so
  do the newest two days, which cannot be judged yet.
"""

from __future__ import annotations

from typing import Final

import pandas as pd

BASE: Final = "USD"
GLITCH: Final = 0.04
MAX_AGE: Final = pd.Timedelta(days=7)  # a rate older than this is too old to use


def yahoo_symbol(currency: str) -> str:
    return f"{currency}=X"


def clean_rates(bars: pd.DataFrame, today: pd.Timestamp) -> tuple[pd.Series, int]:
    """Rates by the day they belong to, and how many were dropped as wrong.

    `today`'s bar is still changing, so it is not used."""
    close = bars.set_index("date")["close"].sort_index()
    close = close.loc[(close.index < today) & (close > 0)]
    close = close.loc[~close.index.duplicated(keep="last")]
    off = (close / close.rolling(5, center=True).median() - 1).abs() > GLITCH
    dates = close.index.to_series().shift(1)
    good = pd.Series(close.to_numpy(), index=pd.DatetimeIndex(dates), name="per_usd")
    good = good.loc[(~off).to_numpy() & dates.notna().to_numpy()]
    return good, int(off.sum())


def as_of(rates: pd.Series, dates: pd.Series | pd.DatetimeIndex) -> pd.Series:
    """The latest rate on or before each date; missing if it is older than MAX_AGE."""
    wanted = pd.DataFrame({"date": pd.DatetimeIndex(dates).as_unit("ns")})
    known = pd.DataFrame(
        {"date": pd.DatetimeIndex(rates.index).as_unit("ns"), "rate": rates.to_numpy("float64")}
    )
    found = pd.merge_asof(wanted, known, on="date", tolerance=MAX_AGE)
    return pd.Series(found["rate"].to_numpy("float64"), index=pd.DatetimeIndex(dates))
