"""GET /assets, /models and /models/{version}."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app.database.models import Asset, ModelMetric, ModelVersion, OhlcvBar
from app.database.session import get_sessionmaker


def seed() -> None:
    with get_sessionmaker()() as s:
        spy = Asset(symbol="SPY", asset_type="etf", name="SPDR S&P 500")
        btc = Asset(symbol="BTC-USD", asset_type="crypto")
        s.add_all([spy, btc])
        s.flush()
        for d in (date(2024, 1, 2), date(2024, 1, 3)):
            s.add(
                OhlcvBar(
                    asset_id=spy.id,
                    date=d,
                    open=1,
                    high=1,
                    low=1,
                    close=1,
                    volume=10,
                    adj_mode="auto_adjust",
                    source="test",
                )
            )
        v = ModelVersion(
            version="logreg-20270101-abc1234-sigmoid",
            model_type="logreg",
            calibration_method="sigmoid",
            horizon=5,
            threshold_mode="vol_scaled",
            threshold_k=0.5,
            feature_list=["hv_20"],
            config={"params": {"C": 0.001}},
            data_snapshot_sha256="d" * 64,
            split_ranges={},
            artifact_path="x",
            is_active=True,
            is_reliable=False,
        )
        s.add(v)
        s.flush()
        s.add(ModelMetric(model_version_id=v.id, split="calib", metric_name="log_loss", value=1.1))
        s.commit()


def test_assets(client: TestClient) -> None:
    seed()
    body = client.get("/api/v1/assets").json()
    assert [a["symbol"] for a in body] == ["BTC-USD", "SPY"]
    spy = body[1]
    assert (
        spy["bars"] == 2 and spy["first_date"] == "2024-01-02" and spy["last_date"] == "2024-01-03"
    )
    assert body[0]["bars"] == 0 and body[0]["first_date"] is None
    assert [a["symbol"] for a in client.get("/api/v1/assets?type=crypto").json()] == ["BTC-USD"]
    assert client.get("/api/v1/assets?type=bond").status_code == 422


def test_models(client: TestClient) -> None:
    seed()
    body = client.get("/api/v1/models").json()
    assert len(body) == 1
    m = body[0]
    assert m["version"] == "logreg-20270101-abc1234-sigmoid"
    assert m["is_active"] and not m["is_reliable"]
    assert m["metrics"] == {"calib": {"log_loss": 1.1}}
    detail = client.get(f"/api/v1/models/{m['version']}").json()
    assert detail["feature_list"] == ["hv_20"] and detail["config"]["params"]["C"] == 0.001
    assert client.get("/api/v1/health").json()["active_model_version"] == m["version"]


def test_unknown_model_uses_error_envelope(client: TestClient) -> None:
    r = client.get("/api/v1/models/xgb-19990101-nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "MODEL_NOT_FOUND"


def _artifact(tmp: Path, name: str, meta: dict[str, object]) -> str:
    folder = tmp / name
    folder.mkdir()
    (folder / "metadata.json").write_text(json.dumps(meta))
    return str(folder)


def test_model_evaluation(client: TestClient, tmp_path: Path) -> None:
    holdout = {
        "n": 100,
        "log_loss": 1.09,
        "brier": 0.66,
        "ece": 0.07,
        "accuracy": 0.38,
        "log_loss_skill": 0.01,
        "confusion_matrix": [[1, 2, 3], [4, 5, 6], [7, 8, 9]],
    }
    meta = {
        "classes": ["DOWN", "SIDEWAYS", "UP"],
        "trained_on": "train+val",
        "training_rows": {"start": "2010-03-31", "end": "2020-12-26", "rows": 650},
        "calibration_rows": {
            "fit": {"rows": 70, "start": "2021-01-08", "end": "2022-02-05"},
            "holdout": {"rows": 30, "start": "2022-02-18", "end": "2022-06-25"},
        },
        "calibration_holdout_metrics": {"none": holdout, "sigmoid": {**holdout, "ece": 0.06}},
        "reliability": {
            "reliable": False,
            "ece_ok": False,
            "beats_climatology": True,
            "curves_in_bands": False,
            "provisional": True,
            "checked_on": "calibration holdout",
            "bands": {
                "ok": False,
                "bins_checked": 7,
                "misses": [{"class": "UP", "bin": 3, "predicted": 0.35, "lo": 0.24, "hi": 0.29}],
            },
        },
        "reliability_curves": {"after": {"up": {"prob_pred": [0.3], "prob_true": [0.25]}}},
        "abstention": {
            "abstain_share": 1.0,
            "reason_share": {"MODEL_UNRELIABLE": 1.0},
            "coverage_curve": [{"threshold": 0.33, "coverage": 1.0, "rows": 30, "accuracy": 0.4}],
        },
        "metrics": {"cv": {"mean": {"log_loss": 1.07}}},
        "base_version": "logreg-x",  # importance is stored with the uncalibrated base model
    }
    with get_sessionmaker()() as s:
        for version, path, method in (
            ("logreg-x-sigmoid", _artifact(tmp_path, "calibrated", meta), "sigmoid"),
            (
                "logreg-x",
                _artifact(tmp_path, "raw", {"feature_importance": {"hv_20": 0.7, "rsi_14": 0.3}}),
                None,
            ),
        ):
            s.add(
                ModelVersion(
                    version=version,
                    model_type="logreg",
                    calibration_method=method,
                    horizon=5,
                    threshold_mode="vol_scaled",
                    threshold_k=0.5,
                    feature_list=["hv_20"],
                    config={},
                    data_snapshot_sha256="d" * 64,
                    split_ranges={},
                    artifact_path=path,
                    is_active=False,
                    is_reliable=False,
                )
            )
        s.commit()

    body = client.get("/api/v1/models/logreg-x-sigmoid/evaluation").json()
    rel = body["reliability"]
    assert rel["max_ece"] == 0.05 and rel["ece"] == 0.06  # the chosen method's ECE
    assert not rel["reliable"] and rel["beats_climatology"] and rel["bins_checked"] == 7
    assert rel["misses"] == [{"class": "UP", "bin": 3, "predicted": 0.35, "lo": 0.24, "hi": 0.29}]
    assert body["calibration_holdout"] == {"rows": 30, "start": "2022-02-18", "end": "2022-06-25"}
    assert body["holdout_metrics"]["sigmoid"]["confusion_matrix"][2] == [7, 8, 9]
    assert body["curves"]["after"]["up"]["prob_true"] == [0.25]
    assert body["coverage_curve"][0]["coverage"] == 1.0 and body["cv_mean"]["log_loss"] == 1.07

    # climatology on the same rows, from skill = 1 − model / climatology
    assert abs(body["climatology_holdout"]["log_loss"] - 1.09 / (1 - 0.01)) < 1e-12
    assert body["climatology_holdout"]["brier"] is None  # no Brier skill stored → not invented
    fi = body["feature_importance"]
    assert fi["method"] == "mean_abs_coefficient" and fi["source_version"] == "logreg-x"
    assert [v["feature"] for v in fi["values"]] == ["hv_20", "rsi_14"]

    assert body["test_metrics"] is None and body["test_evaluated_at"] is None  # not evaluated yet
    with get_sessionmaker()() as s:
        from app.prediction import registry  # noqa: PLC0415

        registry.record_metrics(
            s,
            "logreg-x-sigmoid",
            "test",
            {"log_loss": 1.07, "ece": 0.02, "n": 9},
            {"evaluated_at": "2026-12-23T07:35:56+00:00"},
        )
        s.commit()
    body = client.get("/api/v1/models/logreg-x-sigmoid/evaluation").json()
    assert body["test_metrics"] == {"log_loss": 1.07, "ece": 0.02}  # only known metric names kept
    assert body["test_evaluated_at"] == "2026-12-23T07:35:56+00:00"

    raw = client.get("/api/v1/models/logreg-x/evaluation").json()  # never calibrated
    assert raw["reliability"] is None and raw["holdout_metrics"] == {} and raw["curves"] == {}
    assert (
        raw["climatology_holdout"] is None
        and raw["feature_importance"]["source_version"] == "logreg-x"
    )
    missing = client.get("/api/v1/models/nope/evaluation")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "MODEL_NOT_FOUND"
