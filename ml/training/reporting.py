"""Small helpers shared by the training scripts."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def fmt(table: pd.DataFrame, digits: int = 4) -> str:
    """A pandas table as a Markdown table (floats to `digits` decimals, ints with commas)."""

    def cell(v: Any) -> str:
        if isinstance(v, float | np.floating):
            return "–" if np.isnan(v) else f"{v:.{digits}f}"
        return f"{v:,}" if isinstance(v, int | np.integer) else str(v)

    head = ["", *map(str, table.columns)]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for idx, row in zip(table.index, table.itertuples(index=False), strict=True):
        lines.append("| " + " | ".join([str(idx), *map(cell, row)]) + " |")
    return "\n".join(lines)
