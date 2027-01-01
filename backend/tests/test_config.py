from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from app.core.config import DEFAULT_CONFIG_PATH, AppConfig, load_config


@pytest.fixture
def raw() -> dict[str, Any]:
    with open(DEFAULT_CONFIG_PATH) as fh:
        return yaml.safe_load(fh)  # type: ignore[no-any-return]


def test_default_config_loads() -> None:
    cfg = load_config(DEFAULT_CONFIG_PATH)
    assert cfg.benchmark == "SPY"
    assert len(cfg.universe) >= 25
    assert cfg.labels.horizon == 5
    assert cfg.splits.embargo_days >= cfg.labels.horizon  # embargo must cover label overlap
    assert cfg.backtest.allow_short is False


def test_config_file_path_override(tmp_path: Path, raw: dict[str, Any]) -> None:
    raw["labels"]["horizon"] = 10
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump(raw))
    assert load_config(p).labels.horizon == 10


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("splits", "val_end"), "2017-01-01"),  # out of order
        (("detector", "weights", "z"), 0.9),  # weights no longer sum to 1
        (("detector", "categories"), [65, 40, 85]),  # not increasing
        (("benchmark",), "VOO"),  # benchmark not in universe
        (("labels", "threshold_mode"), "quantile"),  # unknown mode
        (("data", "unknown_key"), 1),  # typo protection
        (("universe",), ["SPY", "^NSEI"]),  # an index would reach the models
        (("indices",), ["QQQ"]),  # a fund is not an index
        (("indices",), ["^NSEI", "^NSEI"]),  # duplicates
        (("index_alerts", "unusual"), 0.9995),  # above the extreme level
    ],
)
def test_invalid_config_rejected(raw: dict[str, Any], path: tuple[str, ...], value: Any) -> None:
    node = raw
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    with pytest.raises(ValidationError):
        AppConfig.model_validate(raw)
