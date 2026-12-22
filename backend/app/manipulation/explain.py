"""Alerts: the payload and the plain-language explanation for one scored day (plan §12.3).

Every alert carries the same limitations note, because the detector sees only daily OHLCV and
genuine news can produce identical patterns. Wording deliberately describes *what the numbers
did*, never intent.
"""

from __future__ import annotations

import math
from typing import Any, Final

import pandas as pd

from app.manipulation.rules import RULE_NAMES
from app.manipulation.scoring import DETECTOR_VERSION, rules_fired

LIMITATIONS: Final = (
    "Suspicious Activity Scores identify statistically unusual price-volume behaviour using "
    "daily OHLCV only. Genuine news (earnings, M&A, index inclusion, macro events, retail "
    "enthusiasm) can create identical patterns. An alert is not evidence of manipulation. "
    "QUANTX does not detect spoofing, layering or wash trading."
)
CATEGORY_TEXT: Final = {
    "LOW": "Low suspicion",
    "MODERATE": "Moderate suspicion",
    "HIGH": "High suspicion",
    "CRITICAL": "Critical anomaly",
}
PATTERN_TEXT: Final = {
    "PUMP_AND_DUMP_PATTERN": "a sharp run-up on heavy volume followed by a rapid reversal",
    "PUMP_PHASE_SUSPECTED": "a sharp run-up on heavy volume with expanding volatility",
    "VOLUME_ANOMALY": "unusually heavy trading",
    "PRICE_VOLUME_DIVERGENCE": "price and volume moving out of step",
}


def _num(row: pd.Series, key: str) -> float | None:
    v = row.get(key)
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v)


def explain(symbol: str, row: pd.Series) -> str:
    """One paragraph: score and category, the strongest signals, the pattern, the caveat."""
    day = pd.Timestamp(row["date"]).date().isoformat()
    score = float(row["sas"])
    parts = [f"{symbol} on {day}: score {score:.0f} ({CATEGORY_TEXT[row['category']]})."]
    facts = []
    vr, zv = _num(row, "vol_ratio"), _num(row, "z_vol")
    if vr is not None and (vr >= 2 or (zv or 0) >= 2):
        facts.append(f"volume was {vr:.1f}× its 60-day median" + (f" (z = {zv:.1f})" if zv else ""))
    zr = _num(row, "z_ret")
    if zr is not None and abs(zr) >= 2:
        facts.append(f"the day's return was unusual (z = {zr:+.1f})")
    z5 = _num(row, "z_ret5")
    if z5 is not None and abs(z5) >= 2:
        facts.append(f"the 5-day move was unusual (z = {z5:+.1f})")
    vol = _num(row, "vol_ratio_10_60")
    if vol is not None and vol >= 1.5:
        facts.append(f"10-day volatility was {vol:.1f}× its 60-day level")
    run_up, back = _num(row, "run_up_pct"), _num(row, "reversal_pct")
    if run_up is not None and back is not None:
        facts.append(f"a run-up of {run_up:+.0%} had given back {back:.0%} of its gain")
    if facts:
        parts.append(" ".join(["Signals:", "; ".join(facts) + "."]))
    s_if = _num(row, "s_if")
    if s_if is not None and s_if >= 0.9:
        parts.append(
            f"The Isolation Forest ranks this day above {100 * s_if:.1f}% of the trailing "
            "three years."
        )
    fired = rules_fired(row)
    if fired:
        parts.append("Rules fired: " + ", ".join(f"{r} {RULE_NAMES[r]}" for r in fired) + ".")
    label = row.get("pattern_label", "NONE")
    if label in PATTERN_TEXT:
        parts.append(f"Pattern: {label} ({PATTERN_TEXT[label]}).")
    parts.append(
        "This is a statistical anomaly, not evidence of manipulation; genuine news can look "
        "the same."
    )
    return " ".join(parts)


def make_alert(symbol: str, row: pd.Series, label_source: str = "unlabeled") -> dict[str, Any]:
    """The AlertOut payload (plan §18.3) for one scored day."""
    return {
        "symbol": symbol,
        "detection_date": pd.Timestamp(row["date"]).date(),
        "score": round(float(row["sas"]), 2),
        "category": row["category"],
        "pattern_label": row.get("pattern_label", "NONE"),
        "indicators": {
            "z_ret": _num(row, "z_ret"),
            "z_vol": _num(row, "z_vol"),
            "z_range": _num(row, "z_range"),
            "z_ret5": _num(row, "z_ret5"),
            "vol_ratio": _num(row, "vol_ratio"),
            "if_percentile": _num(row, "s_if"),
            "rules_fired": rules_fired(row),
            "run_up_pct": _num(row, "run_up_pct"),
            "reversal_pct": _num(row, "reversal_pct"),
        },
        # each layer's 0–1 contribution before weighting (S_z and S_if after the tail mapping)
        "layers": {
            "statistical": _num(row, "t_z"),
            "rules": _num(row, "s_r"),
            "isolation_forest": _num(row, "t_if"),
        },
        "explanation": explain(symbol, row),
        "label_source": label_source,
        "detector_version": DETECTOR_VERSION,
        "limitations": LIMITATIONS,
    }
