"""Backtests of the full system: walk-forward predictions → decisions → simulated trades.

1. Walk-forward predictions (`wf_store`) give calibrated probabilities and abstention for each
   asset-day, from a model that saw only the past (plan §11.4).
2. The anomaly detector's score for the same day (`anomaly_service`) and the decision engine,
   with each fold's own class returns μ and reliability verdict, turn them into BUY / SELL /
   HOLD / NO TRADE.
3. The event-driven engine simulates the signals (next-open fills, costs, stops, limits).
4. Metrics, the buy-and-hold benchmark, the bootstrap / Lo / deflated Sharpe, cost sensitivity
   and a random-signal baseline are computed (plan §16.3).

`reliability_gate=False` is a research variant. It ignores each fold's failed reliability
verdict, to show what the signals would have done; the system as designed keeps the gate.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.backtesting.engine import Result, Settings, buy_and_hold, run
from app.backtesting.metrics import equity_metrics, periods_per_year, sharpe, summarize
from app.backtesting.stats import (
    COST_LEVELS_BPS,
    bootstrap_sharpe_ci,
    daily_returns,
    deflated_sharpe,
    lo_standard_error,
    random_baseline,
)
from app.core.config import AppConfig
from app.database.models import Asset, BacktestEquity, BacktestRun, SimulatedTrade
from app.decision.batch import make_inputs
from app.decision.engine import Thresholds, decide
from app.decision.expected_return import ClassReturns
from app.prediction.walk_forward import reasons_list
from app.risk.measures import drawdown, max_drawdown

# Strategy configurations tried before a reported backtest: the 27-point threshold grid
# (D35) plus the plan defaults. Used by the deflated Sharpe ratio.
CONFIGS_TRIED = 28


@dataclass
class Spec:
    symbols: list[str]
    start: date
    end: date
    settings: Settings
    thresholds: Thresholds
    reliability_gate: bool = True
    name: str = "backtest"
    random_seeds: int = 100
    cost_levels: tuple[int, ...] = COST_LEVELS_BPS
    n_trials: int = CONFIGS_TRIED


@dataclass
class Outcome:
    result: Result
    metrics: dict[str, Any]
    benchmark: pd.DataFrame
    benchmark_metrics: dict[str, Any]
    signals: pd.DataFrame
    signal_counts: dict[str, int]
    stats: dict[str, Any] = field(default_factory=dict)
    wf_run: str | None = None
    provenance: dict[str, Any] = field(default_factory=dict)


def signals_from_predictions(
    preds: pd.DataFrame,
    wf_meta: dict[str, Any],
    sas: pd.DataFrame | None,
    thresholds: Thresholds,
    cfg: AppConfig,
    reliability_gate: bool = True,
) -> pd.DataFrame:
    """One decision per prediction row: symbol, date, decision, size_scale, reasons."""
    folds = {int(f["year"]): f for f in wf_meta["folds"]}
    if sas is not None:
        scores = preds[["symbol", "date"]].merge(
            sas[["symbol", "date", "sas", "category"]], on=["symbol", "date"], how="left"
        )
        scores.index = preds.index
    out = []
    for year, rows in preds.groupby("fold", sort=True):
        fold = folds[int(year)]
        mu = ClassReturns.from_dict(fold["class_returns"])
        reliable = bool(fold["reliable"]) or not reliability_gate
        reasons = [reasons_list(r) for r in rows["reasons"]]
        if not reliability_gate:
            reasons = [[c for c in r if c != "MODEL_UNRELIABLE"] for r in reasons]
        status = ["ABSTAIN" if r else "OK" for r in reasons]
        probs = rows[["p_down", "p_side", "p_up"]].to_numpy("float64")
        inputs = make_inputs(
            rows,
            probs,
            status,
            reasons,
            reliable,
            cfg.labels.k,
            scores.loc[rows.index] if sas is not None else None,
        )
        for x in inputs:
            s = decide(x, mu, thresholds, cfg.costs, cfg.risk)
            out.append(
                {
                    "symbol": s.symbol,
                    "date": s.as_of,
                    "decision": s.decision,
                    "size_scale": 0.5 if "MANIPULATION_CAUTION" in s.reasons else 1.0,
                    "reasons": ";".join(s.reasons),
                }
            )
    return pd.DataFrame(out, columns=["symbol", "date", "decision", "size_scale", "reasons"])


def run_backtest(
    bars: dict[str, pd.DataFrame],
    asset_types: dict[str, str],
    preds: pd.DataFrame,
    wf_meta: dict[str, Any],
    sas: pd.DataFrame | None,
    spec: Spec,
    cfg: AppConfig,
    extras: bool = True,
) -> Outcome:
    lo, hi = pd.Timestamp(spec.start), pd.Timestamp(spec.end)
    bars = {s: bars[s] for s in spec.symbols if s in bars}
    p = preds.loc[preds["symbol"].isin(bars) & preds["date"].between(lo, hi)]
    signals = signals_from_predictions(p, wf_meta, sas, spec.thresholds, cfg, spec.reliability_gate)
    types = {s: asset_types.get(s, "equity") for s in bars}

    def simulate(sig: pd.DataFrame, settings: Settings = spec.settings) -> Result:
        return run(bars, sig, settings, types, start=lo, end=hi)

    result = simulate(signals)
    metrics = summarize(result)
    bench = buy_and_hold(bars, spec.settings, lo, hi, types)
    bench_metrics = equity_metrics(bench)
    outcome = Outcome(
        result,
        metrics,
        bench,
        bench_metrics,
        signals,
        decision_counts_frame(signals),
        wf_run=wf_meta.get("run"),
        provenance={  # what produced these signals (design.md §6.8: model version, data snapshot)
            "model_version": wf_meta.get("recipe_from"),
            "data_snapshot_sha256": wf_meta.get("data_snapshot_sha256"),
            "recipe": wf_meta.get("recipe"),
        },
    )
    if extras:
        outcome.stats = statistics(result, metrics, signals, p, spec, simulate)
        outcome.stats["periods"] = periods(result, bench, cfg)
    return outcome


# Which data each period is, from the point of view of a walk-forward backtest. Every forecast is
# out of sample for the model that made it; what changes is whether the decision thresholds were
# chosen on that period (validation, D35) and whether it is the locked test period (D44).
PERIOD_ROLES = (
    ("before validation", "out of sample for the models and the thresholds"),
    ("validation", "thresholds were chosen here: in sample for the thresholds"),
    ("calibration", "out of sample for the walk-forward models and the thresholds"),
    ("test", "locked test period, for the final evaluation only"),
)


def _between(dates: pd.Series | pd.Index, lo: pd.Timestamp | None, hi: pd.Timestamp | None) -> Any:
    """Mask of dates in (lo, hi]; an open end when lo or hi is None."""
    mask = np.ones(len(dates), dtype=bool)
    values = pd.DatetimeIndex(dates)
    if lo is not None:
        mask &= values > lo
    if hi is not None:
        mask &= values <= hi
    return mask


def _chained_return(
    series: pd.Series, lo: pd.Timestamp | None, hi: pd.Timestamp | None
) -> tuple[float, pd.Series]:
    """Return over (lo, hi], measured from the last value at or before lo (or the first value)."""
    part = series.loc[_between(series.index, lo, hi)]
    if part.empty:
        return float("nan"), part
    before = series.loc[series.index <= lo] if lo is not None else series.iloc[:0]
    start = float(before.iloc[-1]) if len(before) else float(part.iloc[0])
    return float(part.iloc[-1] / start - 1), pd.concat(
        [pd.Series([start]), part.reset_index(drop=True)]
    )


def periods(result: Result, benchmark: pd.DataFrame, cfg: AppConfig) -> list[dict[str, Any]]:
    """The run's results split at the project's split boundaries (design.md §6.8: separate
    in-sample, validation and out-of-sample results). Returns are chained: each period starts
    from the previous period's last value, so the periods compound to the total."""
    sp = cfg.splits
    cuts = [
        None,
        pd.Timestamp(sp.train_end),
        pd.Timestamp(sp.val_end),
        pd.Timestamp(sp.calib_end),
        None,
    ]
    eq = result.equity.set_index("date")["equity"]
    bench = benchmark.set_index("date")["equity"] if len(benchmark) else pd.Series(dtype=float)
    out = []
    for (name, role), lo, hi in zip(PERIOD_ROLES, cuts[:-1], cuts[1:], strict=True):
        ret, path = _chained_return(eq, lo, hi)
        if path.empty:
            continue
        part = eq.loc[_between(eq.index, lo, hi)]
        b_ret, _ = _chained_return(bench, lo, hi)
        entries = (
            result.trades["entry_date"] if len(result.trades) else pd.Series(dtype="datetime64[ns]")
        )
        out.append(
            {
                "period": name,
                "role": role,
                "start": part.index[0].date().isoformat(),
                "end": part.index[-1].date().isoformat(),
                "total_return": ret,
                "sharpe": sharpe(daily_returns(path), periods_per_year(part.index.to_series()))
                if len(part) > 2
                else float("nan"),
                "max_drawdown": max_drawdown(path.to_numpy()),
                "n_trades": int(_between(entries, lo, hi).sum()),
                "benchmark_total_return": b_ret,
            }
        )
    return out


def decision_counts_frame(signals: pd.DataFrame) -> dict[str, int]:
    counts = signals["decision"].value_counts().to_dict()
    return {d: int(counts.get(d, 0)) for d in ("BUY", "SELL", "HOLD", "NO_TRADE")}


def statistics(
    result: Result,
    metrics: dict[str, Any],
    signals: pd.DataFrame,
    candidates: pd.DataFrame,
    spec: Spec,
    simulate: Any,
) -> dict[str, Any]:
    eq = result.equity
    out: dict[str, Any] = {}
    if len(eq) > 2:
        r = daily_returns(eq["equity"])
        ppy = periods_per_year(eq["date"])
        lo_ci, hi_ci = bootstrap_sharpe_ci(r, ppy)
        out["sharpe_ci95"] = [lo_ci, hi_ci]
        out["sharpe_se_lo2002"] = lo_standard_error(r, ppy)
        out["deflated_sharpe"] = deflated_sharpe(r, spec.n_trials)
        out["n_trials"] = spec.n_trials
    s = spec.settings
    out["cost_sensitivity"] = []
    for bps in spec.cost_levels:
        alt = Settings(
            **{**asdict(s), "commission_bps": bps, "slippage_bps": 0.0, "crypto_slippage_bps": 0.0}
        )
        m = summarize(simulate(signals, alt))
        out["cost_sensitivity"].append(
            {
                "bps_per_side": bps,
                **{
                    k: m[k]
                    for k in ("total_return", "sharpe", "max_drawdown", "n_trades", "total_costs")
                },
            }
        )
    if metrics["n_trades"] and spec.random_seeds:
        cands = candidates.loc[candidates["has_features"], ["symbol", "date"]]
        out["random_baseline"] = random_baseline(
            lambda sig: summarize(simulate(sig)), signals, cands, metrics, spec.random_seeds
        )
    return out


# ---------------------------------------------------------------- persistence


def _clean(d: Any) -> Any:
    """JSON-safe: NaN / inf → None, numpy scalars → Python."""
    if isinstance(d, dict):
        return {k: _clean(v) for k, v in d.items()}
    if isinstance(d, list | tuple):
        return [_clean(v) for v in d]
    if isinstance(d, np.generic):
        d = d.item()
    if isinstance(d, float) and not math.isfinite(d):
        return None
    return d


def save(session: Session, run_row: BacktestRun, o: Outcome) -> BacktestRun:
    """Store an outcome on an existing run row (equity curve, trades, metrics)."""
    eq = o.result.equity.copy()
    eq["drawdown"] = drawdown(eq["equity"]) if len(eq) else []
    bench = o.benchmark.set_index("date")["equity"] if len(o.benchmark) else pd.Series(dtype=float)
    for row in eq.itertuples(index=False):
        b = bench.get(row.date)
        session.add(
            BacktestEquity(
                run_id=run_row.id,
                date=row.date.date(),
                equity=float(row.equity),
                cash=float(row.cash),
                exposure=float(row.exposure),
                drawdown=float(row.drawdown),
                benchmark_equity=None if b is None or b != b else float(b),
            )
        )
    ids = dict(session.query(Asset.symbol, Asset.id).all())
    for t in o.result.trades.itertuples(index=False):
        session.add(
            SimulatedTrade(
                run_id=run_row.id,
                asset_id=ids[t.symbol],
                side=t.side,
                entry_date=t.entry_date.date(),
                entry_price=float(t.entry_price),
                exit_date=t.exit_date.date(),
                exit_price=float(t.exit_price),
                quantity=float(t.quantity),
                costs=float(t.costs),
                pnl=float(t.pnl),
                return_pct=float(t.return_pct),
                exit_reason=None if t.exit_reason == "end" else t.exit_reason,
            )
        )
    run_row.metrics = _clean(
        {
            **o.metrics,
            **o.stats,
            "signal_counts": o.signal_counts,
            "skipped_orders": o.result.orders["reason"].value_counts().to_dict(),
            "walk_forward_run": o.wf_run,
            **o.provenance,
        }
    )
    run_row.benchmark_metrics = _clean(o.benchmark_metrics)
    run_row.status = "done"
    run_row.finished_at = datetime.now(UTC)
    session.commit()
    return run_row


# ---------------------------------------------------------------- API job

API_RANDOM_SEEDS = 20  # fewer than the report's 100, to keep an interactive run short


def run_job(
    factory: Any, job_id: int, run_id: int, req: dict[str, Any], cfg: AppConfig, artifact_root: Any
) -> None:
    """Background task for POST /backtests: run, store, and record the outcome."""
    from pathlib import Path

    from app.backtesting.engine import buy_and_hold as bh
    from app.core.exceptions import InsufficientData, QuantXError
    from app.database.models import Job
    from app.database.repositories.market import load_bars
    from app.prediction.wf_store import FOLDER, load_run
    from app.services import anomaly_service

    def mark(**job: Any) -> None:
        with factory() as s:
            row = s.get(Job, job_id)
            for k, v in job.items():
                setattr(row, k, v)
            s.commit()

    mark(status="running", progress=0.05)
    try:
        with factory() as s:
            run_row = s.get(BacktestRun, run_id)
            run_row.status = "running"
            s.commit()
            symbols = list(req["symbols"])
            types = {a.symbol: a.asset_type for a in s.query(Asset).all()}
            needed = symbols + (["SPY"] if req["benchmark"] == "SPY" else [])
            bars = {sym: load_bars(s, sym) for sym in dict.fromkeys(needed)}
            folder = (
                Path(artifact_root) / FOLDER / req["walk_forward_run"]
                if req.get("walk_forward_run")
                else None
            )
            preds, meta = load_run(folder, Path(artifact_root))
            lo, hi = pd.Timestamp(req["start"]), pd.Timestamp(req["end"])
            if not (preds["symbol"].isin(symbols) & preds["date"].between(lo, hi)).any():
                raise InsufficientData(
                    "No walk-forward predictions for these symbols and dates.",
                    {"predictions_cover": [meta["first_date"], meta["last_date"]]},
                )
            try:
                sas = anomaly_service.scored(s, cfg).table
            except InsufficientData:
                sas = None
            mark(progress=0.3)
            settings = Settings.from_config(
                cfg,
                initial_capital=req["initial_capital"],
                commission_bps=req["commission_bps"],
                slippage_bps=req["slippage_bps"],
                risk_per_trade=req["risk_per_trade"],
                max_position_pct=req["max_position_pct"],
                k_sl=req["k_sl"],
                k_tp=req["k_tp"],
            )
            overrides = {k: v for k, v in (req.get("thresholds") or {}).items() if v is not None}
            thresholds = Thresholds.from_config(cfg.decision).replace(**overrides)
            spec = Spec(
                symbols,
                lo.date(),
                hi.date(),
                settings,
                thresholds,
                req["reliability_gate"],
                run_row.name,
                random_seeds=API_RANDOM_SEEDS,
            )
            outcome = run_backtest(
                {k: bars[k] for k in symbols}, types, preds, meta, sas, spec, cfg
            )
            if req["benchmark"] == "SPY":
                outcome.benchmark = bh({"SPY": bars["SPY"]}, settings, lo, hi, types)
                outcome.benchmark_metrics = equity_metrics(outcome.benchmark)
                outcome.stats["periods"] = periods(outcome.result, outcome.benchmark, cfg)
            mark(progress=0.9)
            save(s, run_row, outcome)
        mark(status="done", progress=1.0, result_ref=f"backtest_runs/{run_id}")
    except Exception as exc:  # noqa: BLE001 - the job and its run must end in a final state
        message = exc.message if isinstance(exc, QuantXError) else f"Unexpected error: {exc}"
        with factory() as s:
            row = s.get(BacktestRun, run_id)
            if row is not None:
                row.status, row.error = "failed", message
                row.finished_at = datetime.now(UTC)
            s.commit()
        mark(status="failed", error=message)
