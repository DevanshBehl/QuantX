import { type FormEvent, useMemo, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'

import { PriceChart, type Marker } from '../charts/PriceChart'
import { SeriesChart } from '../charts/SeriesChart'
import { Page } from '../components/layout/Page'
import { PageHeader } from '../components/layout/PageHeader'
import { Segmented } from '../components/ui/Controls'
import { StatusBadge, type Status } from '../components/ui/Badges'
import { Card } from '../components/ui/Card'
import { Icon } from '../components/ui/Icon'
import { MetricGrid, MetricValue } from '../components/ui/Metric'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { useAssets, useBacktest, useBacktests, useBacktestTrades, useCreateBacktest, useJob, useOhlcv } from '../hooks/useApi'
import { num, pct, price } from '../lib/format'
import { DEVELOPMENT_END, exitReason, TERMS } from '../lib/glossary'
import type { BacktestResult } from '../services/endpoints'
import { series as palette } from '../theme/tokens'
import { FundStrategies } from './FundStrategies'
import { APP } from './registry'

const EXIT_SHORT: Record<string, string> = { sl: 'Stop-loss', tp: 'Target', time: 'Time exit', signal: 'Sell signal', end: 'End' }
const RUN_STATUS: Record<string, Status> = { queued: 'QUEUED', running: 'RUNNING', done: 'COMPLETED', failed: 'FAILED' }
const NO_DATES: string[] = []
const NO_SERIES = {}
const NO_OVERLAYS: never[] = []
const NO_PANES = { rsi: false, macd: false }

type M = Record<string, unknown>
const n = (m: M | null | undefined, k: string) => (typeof m?.[k] === 'number' ? (m[k] as number) : null)

// ---------------------------------------------------------------- new run form

function RunForm() {
  const assets = useAssets()
  const create = useCreateBacktest()
  const navigate = useNavigate()
  const [symbols, setSymbols] = useState<string[]>(['SPY', 'QQQ', 'AAPL', 'MSFT', 'BTC-USD'])
  const [f, setF] = useState({
    name: '', start: '2016-01-01', end: DEVELOPMENT_END, capital: '100000', commission: '10', slippage: '5',
    risk: '1', k_sl: '2', k_tp: '3', gate: true, benchmark: 'buy_and_hold' as 'buy_and_hold' | 'SPY',
  })
  const days = (Date.parse(f.end) - Date.parse(f.start)) / 86_400_000
  const problems = [
    symbols.length === 0 && 'Choose at least one asset.',
    symbols.length > 30 && 'Choose at most 30 assets.',
    !(days >= 365) && 'The period must be at least one year, with the start before the end.',
    !(Number(f.capital) > 0) && 'Capital must be positive.',
    !(Number(f.risk) >= 0.1 && Number(f.risk) <= 5) && 'Risk per trade must be 0.1% to 5%.',
  ].filter(Boolean) as string[]
  const intoTest = f.end > DEVELOPMENT_END
  const toggle = (s: string) => setSymbols(symbols.includes(s) ? symbols.filter((x) => x !== s) : [...symbols, s])

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (problems.length) return
    create.mutate(
      {
        name: f.name || undefined, symbols, start: f.start, end: f.end, initial_capital: Number(f.capital),
        commission_bps: Number(f.commission), slippage_bps: Number(f.slippage), risk_per_trade: Number(f.risk) / 100,
        k_sl: Number(f.k_sl), k_tp: Number(f.k_tp), reliability_gate: f.gate, benchmark: f.benchmark,
        allow_short: false, max_position_pct: 0.2, // the API's defaults: long only, 20% per asset
      },
      { onSuccess: (r) => navigate(`${APP}/backtesting/${r.run_id}`, { state: { jobId: r.job_id } }) },
    )
  }
  const input = 'num mt-1 w-full'
  return (
    <Card title="New backtest" nature="simulated" description="Simulates the full system on walk-forward (out-of-sample) predictions. Runs in the background.">
      <form onSubmit={submit} className="space-y-4" aria-label="New backtest">
        <fieldset>
          <legend className="flex w-full items-center justify-between text-xs text-text-muted">
            <span>Assets ({symbols.length} selected)</span>
            <span className="flex gap-2">
              <button type="button" className="text-accent hover:underline" onClick={() => setSymbols((assets.data ?? []).map((a) => a.symbol))}>All</button>
              <button type="button" className="text-accent hover:underline" onClick={() => setSymbols([])}>None</button>
            </span>
          </legend>
          <div className="mt-2 grid grid-cols-3 gap-1 sm:grid-cols-5 xl:grid-cols-7">
            {(assets.data ?? []).map((a) => (
              <label key={a.symbol} className={`flex cursor-pointer items-center gap-1.5 rounded-[5px] border px-2 py-1 text-xs ${symbols.includes(a.symbol) ? 'border-accent/60 bg-accent-soft/50' : 'border-border'}`}>
                <input type="checkbox" checked={symbols.includes(a.symbol)} onChange={() => toggle(a.symbol)} className="accent-[#10B981]" />
                {a.symbol}
              </label>
            ))}
          </div>
        </fieldset>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-6">
          <label className="text-xs text-text-muted">Start<input type="date" value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} className={input} /></label>
          <label className="text-xs text-text-muted">End<input type="date" value={f.end} onChange={(e) => setF({ ...f, end: e.target.value })} className={input} /></label>
          <label className="text-xs text-text-muted">Capital ($)<input type="number" min={1} value={f.capital} onChange={(e) => setF({ ...f, capital: e.target.value })} className={input} /></label>
          <label className="text-xs text-text-muted">Commission (basis points each way)<input type="number" min={0} max={100} value={f.commission} onChange={(e) => setF({ ...f, commission: e.target.value })} className={input} /></label>
          <label className="text-xs text-text-muted">Slippage (basis points each way)<input type="number" min={0} max={100} value={f.slippage} onChange={(e) => setF({ ...f, slippage: e.target.value })} className={input} /></label>
          <label className="text-xs text-text-muted">Risk per trade (%)<input type="number" min={0.1} max={5} step="any" value={f.risk} onChange={(e) => setF({ ...f, risk: e.target.value })} className={input} /></label>
          <label className="text-xs text-text-muted">Stop (× ATR)<input type="number" min={0.1} max={10} step="any" value={f.k_sl} onChange={(e) => setF({ ...f, k_sl: e.target.value })} className={input} /></label>
          <label className="text-xs text-text-muted">Target (× ATR)<input type="number" min={0.1} max={20} step="any" value={f.k_tp} onChange={(e) => setF({ ...f, k_tp: e.target.value })} className={input} /></label>
          <label className="text-xs text-text-muted">Benchmark
            <select value={f.benchmark} onChange={(e) => setF({ ...f, benchmark: e.target.value as 'buy_and_hold' | 'SPY' })} className="mt-1 w-full">
              <option value="buy_and_hold">Buy and hold, same assets</option>
              <option value="SPY">Buy and hold SPY</option>
            </select>
          </label>
          <label className="col-span-2 text-xs text-text-muted md:col-span-3">Name (optional)<input value={f.name} maxLength={200} onChange={(e) => setF({ ...f, name: e.target.value })} className="mt-1 w-full" /></label>
        </div>
        <label className="flex items-start gap-2 text-xs">
          <input type="checkbox" checked={f.gate} onChange={(e) => setF({ ...f, gate: e.target.checked })} className="mt-0.5 accent-[#10B981]" />
          <span>
            <span className="font-medium">Reliability gate</span>
            <span className="block text-text-faint">On: the system as designed (no trades while the model is unreliable). Off: a research variant that ignores only this gate.</span>
          </span>
        </label>
        {intoTest && (
          <p className="flex gap-1.5 rounded-md border border-warning/40 bg-warning/5 p-2 text-xs text-text-muted">
            <Icon name="alert" className="mt-px size-3.5 text-warning" />
            This period reaches past {DEVELOPMENT_END}, into the locked test period reserved for the final evaluation. The run will be marked TEST PERIOD.
          </p>
        )}
        {problems.length > 0 && <ul className="text-xs text-negative">{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
        {create.isError && <ErrorState error={create.error} />}
        <div className="flex items-center gap-3">
          <button type="submit" disabled={problems.length > 0 || create.isPending}
            className="rounded-[5px] bg-accent px-3 py-1.5 text-xs font-medium text-bg hover:bg-accent/90 disabled:opacity-40">
            {create.isPending ? 'Starting…' : 'Run backtest'}
          </button>
          <span className="text-[11px] text-text-faint">Orders fill at the next bar's open, with costs. Long only.</span>
        </div>
      </form>
    </Card>
  )
}

// ---------------------------------------------------------------- run detail

const ROWS: { k: string; label: string; f: (v: number | null) => string; bench?: boolean }[] = [
  { k: 'total_return', label: 'Total return', f: (v) => pct(v, 1, true), bench: true },
  { k: 'cagr', label: 'Annual growth rate (CAGR)', f: (v) => pct(v, 1, true), bench: true },
  { k: 'sharpe', label: 'Sharpe ratio', f: (v) => num(v, 2), bench: true },
  { k: 'sortino', label: 'Sortino ratio', f: (v) => num(v, 2), bench: true },
  { k: 'volatility', label: 'Volatility (annualised)', f: (v) => pct(v, 1), bench: true },
  { k: 'max_drawdown', label: 'Deepest drawdown', f: (v) => pct(v, 1), bench: true },
  { k: 'n_trades', label: 'Trades', f: (v) => num(v, 0) },
  { k: 'win_rate', label: 'Win rate', f: (v) => pct(v, 1) },
  { k: 'profit_factor', label: 'Profit factor', f: (v) => num(v, 2) },
  { k: 'avg_trade_return', label: 'Average trade return', f: (v) => pct(v, 2, true) },
  { k: 'avg_bars_held', label: 'Average days held', f: (v) => num(v, 1) },
  { k: 'exposure', label: 'Share of days invested', f: (v) => pct(v, 1) },
  { k: 'total_costs', label: 'Costs paid', f: (v) => (v === null ? '–' : `$${num(v, 0)}`) },
  { k: 'turnover', label: 'Turnover (× starting capital)', f: (v) => num(v, 1) },
]

function TradeChart({ run }: { run: BacktestResult }) {
  const symbols = (run.config.symbols as string[] | undefined) ?? []
  const all = useBacktestTrades(run.run_id, 1, 500)
  const traded = useMemo(() => [...new Set((all.data?.trades ?? []).map((t) => t.symbol))], [all.data])
  const [pick, setPick] = useState<string | undefined>(undefined)
  const sym = pick ?? traded[0] ?? symbols[0]
  const start = run.config.start as string
  const end = run.config.end as string
  const bars = useOhlcv(sym ?? '', start, end)
  const markers = useMemo<Marker[]>(
    () => (all.data?.trades ?? []).filter((t) => t.symbol === sym).flatMap((t) => [
      { date: t.entry_date, label: 'Buy', kind: 'entry' as const },
      ...(t.exit_date ? [{ date: t.exit_date, label: EXIT_SHORT[t.exit_reason ?? 'end'] ?? 'Exit', kind: 'exit' as const }] : []),
    ]),
    [all.data, sym],
  )
  if (!sym) return null
  return (
    <Card title="Trades on the price chart" nature="simulated" description="Each simulated trade: a buy at the next day's open, and its exit labelled with the reason."
      actions={
        <label className="flex items-center gap-1.5 text-xs text-text-faint">Asset
          <select value={sym} onChange={(e) => setPick(e.target.value)}>
            {symbols.map((s) => <option key={s} value={s}>{s}{traded.includes(s) ? '' : ' (no trades)'}</option>)}
          </select>
        </label>
      }>
      {bars.isError ? <ErrorState error={bars.error} /> : !bars.data || !all.data ? <Skeleton className="h-72" />
        : <PriceChart bars={bars.data.bars} dates={NO_DATES} series={NO_SERIES} overlays={NO_OVERLAYS} panes={NO_PANES} markers={markers} height={300} />}
    </Card>
  )
}

function TradeLog({ id }: { id: number }) {
  const [page, setPage] = useState(1)
  const q = useBacktestTrades(id, page, 25)
  const pages = q.data ? Math.max(1, Math.ceil(q.data.total / q.data.page_size)) : 1
  return (
    <Card title="Trade log" nature="simulated" flush description={q.data ? `${q.data.total} simulated trades` : undefined}
      actions={q.data && pages > 1 ? (
        <div className="flex items-center gap-2 text-xs">
          <button type="button" disabled={page <= 1} onClick={() => setPage(page - 1)} className="rounded-[5px] border border-border px-2 py-0.5 disabled:opacity-40">Previous</button>
          <span className="num text-text-faint">{page} / {pages}</span>
          <button type="button" disabled={page >= pages} onClick={() => setPage(page + 1)} className="rounded-[5px] border border-border px-2 py-0.5 disabled:opacity-40">Next</button>
        </div>
      ) : undefined}>
      {q.isError ? <div className="p-4"><ErrorState error={q.error} /></div>
        : !q.data ? <div className="p-4"><Skeleton className="h-40" /></div>
        : q.data.total === 0 ? <Empty>No trades. With the reliability gate on and an unreliable model, every decision is NO TRADE.</Empty>
        : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] whitespace-nowrap text-[13px]">
              <thead className="text-left text-[11px] font-medium uppercase tracking-wide text-text-faint">
                <tr className="border-b border-border">
                  {['Asset', 'Bought', 'Buy price', 'Sold', 'Sell price', 'Quantity', 'Costs', 'Profit / loss', 'Return', 'Exit reason'].map((h, i) => (
                    <th key={h} scope="col" className={`py-2.5 font-medium ${i === 0 ? 'pl-5 pr-3' : 'px-3'} ${[2, 4, 5, 6, 7, 8].includes(i) ? 'text-right' : ''}`}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {q.data.trades.map((t, i) => (
                  <tr key={i} className="border-b border-border/60 last:border-0 hover:bg-surface-2/70">
                    <td className="py-2 pl-5 pr-3 font-medium">{t.symbol}</td>
                    <td className="num px-3 py-2 text-text-muted">{t.entry_date}</td>
                    <td className="num px-3 py-2 text-right">{price(t.entry_price)}</td>
                    <td className="num px-3 py-2 text-text-muted">{t.exit_date ?? 'open'}</td>
                    <td className="num px-3 py-2 text-right">{price(t.exit_price)}</td>
                    <td className="num px-3 py-2 text-right">{num(t.quantity, t.quantity % 1 ? 4 : 0)}</td>
                    <td className="num px-3 py-2 text-right text-text-muted">{num(t.costs, 2)}</td>
                    <td className={`num px-2 py-1.5 text-right ${(t.pnl ?? 0) >= 0 ? 'text-positive' : 'text-negative'}`}>{num(t.pnl, 0)}</td>
                    <td className={`num px-2 py-1.5 text-right ${(t.return_pct ?? 0) >= 0 ? 'text-positive' : 'text-negative'}`}>{pct(t.return_pct, 2, true)}</td>
                    <td className="px-3 py-2 pr-5 text-xs text-text-muted">{exitReason(t.exit_reason)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
    </Card>
  )
}

function Detail({ id }: { id: number }) {
  const [log, setLog] = useState(false)
  const q = useBacktest(id)
  const location = useLocation()
  const jobId = (location.state as { jobId?: number } | null)?.jobId
  const job = useJob(q.data && (q.data.status === 'queued' || q.data.status === 'running') ? jobId : undefined)
  if (q.isError) return <ErrorState error={q.error} />
  if (!q.data) return <Skeleton className="h-96" />
  const run = q.data
  const m = (run.metrics ?? {}) as M
  const b = (run.benchmark_metrics ?? {}) as M
  const cfg = run.config
  const symbols = (cfg.symbols as string[] | undefined) ?? []
  const curve = run.equity_curve
  const benchPeak = { v: -Infinity }
  const rows = curve.map((p) => {
    const be = p.benchmark_equity ?? null
    if (be !== null) benchPeak.v = Math.max(benchPeak.v, be)
    return { date: p.date, equity: p.equity, benchmark: be, dd: p.drawdown, bdd: be === null ? null : be / benchPeak.v - 1 }
  })
  const ci = m.sharpe_ci95 as [number | null, number | null] | undefined
  const rb = m.random_baseline as { seeds: number; total_return: M; sharpe: M } | undefined
  const costs = (m.cost_sensitivity as M[] | undefined) ?? []
  const counts = (m.signal_counts as Record<string, number> | undefined) ?? {}
  const skipped = (m.skipped_orders as Record<string, number> | undefined) ?? {}
  const tr = n(m, 'total_return')
  const parts = (m.periods as M[] | undefined) ?? []

  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-[15px] font-semibold">{run.name}</h2>
          <StatusBadge status={RUN_STATUS[run.status] ?? 'QUEUED'} />
          {run.includes_test_period && <StatusBadge status="TEST PERIOD" title={`Reaches past ${DEVELOPMENT_END}, into the locked test period.`} />}
          <span className="rounded border border-border px-1.5 py-px text-[10.5px] text-text-muted">{cfg.reliability_gate ? 'Reliability gate on (as designed)' : 'Research variant: reliability gate off'}</span>
        </div>
        <dl className="mt-3 grid grid-cols-2 gap-x-6 gap-y-2 text-xs md:grid-cols-4">
          <div><dt className="text-text-faint">Period</dt><dd className="num">{String(cfg.start)} → {String(cfg.end)}</dd></div>
          <div><dt className="text-text-faint">Universe</dt><dd>{symbols.length} assets: {symbols.slice(0, 6).join(', ')}{symbols.length > 6 ? '…' : ''}</dd></div>
          <div><dt className="text-text-faint">Model</dt><dd className="num truncate">{String(m.model_version ?? 'Not available')}</dd></div>
          <div><dt className="text-text-faint">Data snapshot</dt><dd className="num">{typeof m.data_snapshot_sha256 === 'string' ? m.data_snapshot_sha256.slice(0, 8) : 'Not available'}</dd></div>
          <div><dt className="text-text-faint">Predictions</dt><dd className="num">{String(m.walk_forward_run ?? '–')} (walk-forward)</dd></div>
          <div><dt className="text-text-faint">Costs</dt><dd className="num">{String(cfg.commission_bps)} + {String(cfg.slippage_bps)} basis points each way</dd></div>
          <div><dt className="text-text-faint">Sizing</dt><dd className="num">{pct(Number(cfg.risk_per_trade), 1)} risk · stop {String(cfg.k_sl)}× / target {String(cfg.k_tp)}× ATR</dd></div>
          <div><dt className="text-text-faint">Execution</dt><dd>Next bar's open · long only · ${num(Number(cfg.initial_capital), 0)}</dd></div>
        </dl>
      </Card>

      {(run.status === 'queued' || run.status === 'running') && (
        <Card>
          <div className="flex items-center gap-3 text-sm" role="status">
            <Icon name="clock" className="text-info" />
            <span>{run.status === 'queued' ? 'Queued…' : 'Running: simulating the strategy, the benchmark and the statistics.'}</span>
          </div>
          {job.data && (
            <div className="mt-3 h-1.5 rounded-sm bg-surface-2" role="progressbar" aria-valuenow={Math.round(job.data.progress * 100)} aria-valuemin={0} aria-valuemax={100} aria-label="Backtest progress">
              <div className="h-full rounded-sm bg-info transition-[width] duration-150" style={{ width: `${job.data.progress * 100}%` }} />
            </div>
          )}
        </Card>
      )}
      {run.status === 'failed' && (
        <div role="alert" className="rounded-md border border-negative/40 bg-negative/5 p-3 text-sm">
          <p className="font-medium text-negative">The run failed</p>
          <p className="mt-0.5 text-text-muted">{run.error ?? 'No error message was recorded.'}</p>
        </div>
      )}

      {run.status === 'done' && (
        <>
          {(m.n_trades === 0 || (tr !== null && tr < 0)) && (
            <p className="flex gap-2 rounded-md border border-border-strong bg-surface-2 p-3 text-[13px] text-text-muted">
              <Icon name="info" className="mt-0.5 text-text-faint" />
              {m.n_trades === 0
                ? `No trades: all ${counts.NO_TRADE ?? 0} decisions were NO TRADE. With an unreliable model that is the system working as designed.`
                : 'This run lost money. A negative backtest is a valid research result and is reported as is.'}
            </p>
          )}
          <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
            <Card title="Equity vs benchmark" nature="simulated" description={`$${num(Number(cfg.initial_capital), 0)} start; benchmark: ${cfg.benchmark === 'SPY' ? 'buy and hold SPY' : 'equal-weight buy and hold of the same assets'}.`}
              actions={
                <Segmented label="Scale" value={log ? 'log' : 'linear'} onChange={(v) => setLog(v === 'log')}
                  options={[{ value: 'linear', label: 'Linear' }, { value: 'log', label: 'Log scale', title: 'Equal distances mean equal percentage changes' }]} />
              }>
              <SeriesChart data={rows} log={log} format={(v) => `$${num(v / 1000, 0)}k`} yLabel={log ? 'Portfolio value (log scale)' : 'Portfolio value'}
                series={[{ key: 'equity', label: 'Strategy (simulated)', color: palette.strategy }, { key: 'benchmark', label: 'Buy-and-hold benchmark', color: palette.benchmark, dashed: true }]}
                summary={`Strategy ${pct(tr, 1, true)}, benchmark ${pct(n(b, 'total_return'), 1, true)} over ${curve.length} days.`} />
              <div className="mt-4 border-t border-border pt-3">
                <p className="mb-2 text-xs font-medium text-text">Drawdown: how far below its previous high</p>
                <SeriesChart data={rows} height={160} format={(v) => pct(v, 0)} domain={['auto', 0]} yLabel="Below the high"
                  series={[{ key: 'dd', label: 'Strategy drawdown', color: palette.drawdown, kind: 'area' }, { key: 'bdd', label: 'Benchmark drawdown', color: palette.benchmark, dashed: true }]}
                  summary={`Max drawdown: strategy ${pct(n(m, 'max_drawdown'), 1)}, benchmark ${pct(n(b, 'max_drawdown'), 1)}.`} />
              </div>
            </Card>
            <Card title="Metrics" nature="simulated" flush>
              <table className="w-full text-[13px]">
                <thead className="text-left text-[11px] font-medium uppercase tracking-wide text-text-faint">
                  <tr className="border-b border-border"><th scope="col" className="py-2.5 pl-5 pr-3 font-medium">Metric</th><th scope="col" className="px-3 py-2.5 text-right font-medium">Strategy</th><th scope="col" className="py-2.5 pl-3 pr-5 text-right font-medium">Benchmark</th></tr>
                </thead>
                <tbody>
                  {ROWS.map((r) => (
                    <tr key={r.k} className="border-b border-border/60 last:border-0 hover:bg-surface-2/70">
                      <th scope="row" className="py-2 pl-5 pr-3 text-left font-normal text-text-muted">{r.label}</th>
                      <td className="num px-3 py-2 text-right">{r.f(n(m, r.k))}</td>
                      <td className="num py-2 pl-3 pr-5 text-right text-text-muted">{r.bench ? r.f(n(b, r.k)) : ''}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          </div>

          <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-4 lg:grid-cols-2">
            <Card title="Is it better than chance?" nature="simulated" info={TERMS.deflatedSharpe} description="Uncertainty in the Sharpe ratio and comparison with random signals.">
              <MetricGrid cols={2}>
                <MetricValue label="Sharpe, 95% CI (block bootstrap)" value={ci ? `${num(ci[0], 2)} to ${num(ci[1], 2)}` : 'n/a'} />
                <MetricValue label="Sharpe standard error (Lo 2002)" value={num(n(m, 'sharpe_se_lo2002'), 2)} />
                <MetricValue label="Deflated Sharpe ratio" value={num(n(m, 'deflated_sharpe'), 3)} hint={`Probability the Sharpe is real after ${String(m.n_trials ?? '?')} configurations tried; ≥ 0.95 would be convincing`} />
                <MetricValue label="Configurations tried" value={String(m.n_trials ?? '–')} />
              </MetricGrid>
              <div className="mt-3 border-t border-border pt-3 text-xs text-text-muted">
                {rb ? (
                  <p>
                    Against {rb.seeds} random signal sets with the same number of BUYs per asset, the strategy's total return beats{' '}
                    <span className="num text-text">{pct(rb.total_return.strategy_percentile as number, 0)}</span> of them (random median{' '}
                    <span className="num">{pct(rb.total_return.median as number, 1, true)}</span>, 5–95%{' '}
                    <span className="num">{pct(rb.total_return.p05 as number, 1, true)} to {pct(rb.total_return.p95 as number, 1, true)}</span>).
                  </p>
                ) : <p>No random baseline: the run made no trades to compare.</p>}
              </div>
            </Card>
            <Card title="Cost sensitivity" nature="simulated" info={TERMS.costSensitivity} description="The same signals re-run at other commission levels (no extra slippage).">
              {costs.length === 0 ? <Empty>Not computed for this run.</Empty> : (
                <table className="w-full text-[13px]">
                  <thead className="text-left text-[11px] font-medium uppercase tracking-wide text-text-faint">
                    <tr className="border-b border-border">{['Cost each way (basis points)', 'Total return', 'Sharpe ratio', 'Deepest drawdown', 'Costs paid'].map((h, i) => <th key={h} scope="col" className={`py-1.5 font-medium ${i ? 'text-right' : ''}`}>{h}</th>)}</tr>
                  </thead>
                  <tbody>
                    {costs.map((c) => (
                      <tr key={String(c.bps_per_side)} className="border-b border-border/60">
                        <td className="num py-1.5">{String(c.bps_per_side)}</td>
                        <td className="num py-1.5 text-right">{pct(n(c, 'total_return'), 1, true)}</td>
                        <td className="num py-1.5 text-right">{num(n(c, 'sharpe'), 2)}</td>
                        <td className="num py-1.5 text-right">{pct(n(c, 'max_drawdown'), 1)}</td>
                        <td className="num py-1.5 text-right">${num(n(c, 'total_costs'), 0)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              <p className="mt-3 text-xs text-text-faint">
                Decisions: {(['BUY', 'SELL', 'HOLD', 'NO_TRADE'] as const).map((d) => `${d.replace('_', ' ')} ${counts[d] ?? 0}`).join(' · ')}
                {Object.keys(skipped).length > 0 && <> · orders cut or skipped: {Object.entries(skipped).map(([k, v]) => `${k} ${v}`).join(', ')}</>}
              </p>
            </Card>
          </div>

          {parts.length > 0 && (
            <Card title="Results by period" nature="simulated" flush
              description="The run split at the project's data splits. Every forecast is out of sample for its model; the thresholds were chosen on the validation years, so those results are in sample for the thresholds. Returns chain: each period starts where the previous ended.">
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] whitespace-nowrap text-[13px]">
                  <thead className="text-left text-[11px] font-medium uppercase tracking-wide text-text-faint">
                    <tr className="border-b border-border">
                      {['Period', 'Dates', 'Return', 'Benchmark', 'Sharpe', 'Max drawdown', 'Trades'].map((h, i) => (
                        <th key={h} scope="col" className={`py-2.5 font-medium ${i === 0 ? 'pl-5 pr-3' : 'px-3'} ${i >= 2 ? 'text-right' : ''}`}>{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {parts.map((p) => (
                      <tr key={String(p.period)} className="border-b border-border/60">
                        <th scope="row" className="px-4 py-2 text-left font-medium">
                          {String(p.period)}
                          {p.period === 'validation' && <span className="ml-1.5"><StatusBadge status="IN-SAMPLE" title="The decision thresholds were chosen on this period." /></span>}
                          {p.period === 'test' && <span className="ml-1.5"><StatusBadge status="TEST PERIOD" /></span>}
                          <span className="block text-[11px] font-normal normal-case text-text-faint">{String(p.role)}</span>
                        </th>
                        <td className="num px-3 py-2 text-text-muted">{String(p.start)} → {String(p.end)}</td>
                        <td className="num px-3 py-2 text-right">{pct(n(p, 'total_return'), 1, true)}</td>
                        <td className="num px-3 py-2 text-right text-text-muted">{pct(n(p, 'benchmark_total_return'), 1, true)}</td>
                        <td className="num px-3 py-2 text-right">{num(n(p, 'sharpe'), 2)}</td>
                        <td className="num px-3 py-2 text-right">{pct(n(p, 'max_drawdown'), 1)}</td>
                        <td className="num px-3 py-2 text-right">{num(n(p, 'n_trades'), 0)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          <TradeChart run={run} />
          <TradeLog id={run.run_id} />
        </>
      )}
    </div>
  )
}

// ---------------------------------------------------------------- page

export function Backtesting() {
  const { id } = useParams()
  const runId = id === undefined ? undefined : Number(id)
  const runs = useBacktests()
  return (
    <Page>
      <PageHeader title="Backtesting" nature="simulated"
        subtitle="Historical simulations of the full system on out-of-sample predictions, with costs, against buy-and-hold. Simulated results, not investment performance." />
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-4 2xl:grid-cols-[280px_minmax(0,1fr)]">
        <Card title="Runs" flush actions={runId !== undefined ? <Link to={`${APP}/backtesting`} className="text-xs text-accent hover:underline">New run</Link> : undefined}>
          {runs.isError ? <div className="p-4"><ErrorState error={runs.error} /></div>
            : !runs.data ? <div className="p-4"><Skeleton className="h-40" /></div>
            : runs.data.length === 0 ? <Empty>No runs yet.</Empty>
            : (
              <ul className="max-h-48 overflow-auto py-1 2xl:max-h-[760px]" aria-label="Backtest runs">
                {runs.data.map((r) => (
                  <li key={r.run_id}>
                    <Link to={`${APP}/backtesting/${r.run_id}`} aria-current={r.run_id === runId ? 'page' : undefined}
                      className={`block px-4 py-2 text-xs ${r.run_id === runId ? 'bg-accent-soft/60' : 'hover:bg-surface-2'}`}>
                      <span className="flex items-center justify-between gap-2">
                        <span className="truncate text-[13px] font-medium">{r.name}</span>
                        <StatusBadge status={RUN_STATUS[r.status] ?? 'QUEUED'} />
                      </span>
                      <span className="num mt-0.5 flex justify-between text-text-faint">
                        <span>#{r.run_id} · {r.start.slice(0, 4)}–{r.end.slice(0, 4)}</span>
                        <span>{r.total_return === null || r.total_return === undefined ? '' : pct(r.total_return, 1, true)}</span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
        </Card>
        <div className="min-w-0">{runId === undefined || Number.isNaN(runId) ? <RunForm /> : <Detail key={runId} id={runId} />}</div>
      </div>
      {(runId === undefined || Number.isNaN(runId)) && <FundStrategies />}
    </Page>
  )
}
