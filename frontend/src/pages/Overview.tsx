import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { SeriesChart } from '../charts/SeriesChart'
import { Legend } from '../charts/Legend'
import { animate, axis, axisTitle, grid, tooltip } from '../charts/theme'
import { Page } from '../components/layout/Page'
import { PageHeader } from '../components/layout/PageHeader'
import { CategoryBadge, DecisionBadge, ReliabilityBadge, SASBadge, StatusBadge, type Decision } from '../components/ui/Badges'
import { Card } from '../components/ui/Card'
import { DataNatureBadge } from '../components/ui/DataNatureBadge'
import { Icon } from '../components/ui/Icon'
import { CountUp } from '../components/ui/Motion'
import { ProbabilityBar } from '../components/ui/ProbabilityBar'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { Table, Td, Th, THead, Tr } from '../components/ui/Table'
import { useAnomalyScan, useBacktest, useOverview, useSignals } from '../hooks/useApi'
import { num, pct, price, signClass } from '../lib/format'
import { DEVELOPMENT_END, PATTERN_SHORT, TERMS } from '../lib/glossary'
import { followPointer } from '../lib/motion'
import { colors } from '../theme/tokens'
import type { DataNature } from '../theme/tokens'
import { APP, assetPath } from './registry'

/** One headline figure: what it is, the value, where it comes from and what kind of number it is. */
function Kpi({ label, nature, children, foot }: { label: string; nature: DataNature; children: React.ReactNode; foot?: React.ReactNode }) {
  return (
    <div onPointerMove={followPointer} className="panel relative flex min-w-0 flex-col p-5">
      <p className="text-[13px] text-text-muted">{label}</p>
      <div className="mt-3 min-h-11">{children}</div>
      {foot && <div className="mb-5 mt-2 text-xs leading-snug text-text-faint">{foot}</div>}
      <div className="mt-auto"><DataNatureBadge nature={nature} /></div>
    </div>
  )
}

const BIG = 'num text-[40px] font-semibold leading-none tracking-[-0.03em]'

interface Quote { symbol: string; close: number | null | undefined; change: number | null | undefined }

/** The last stored closes drifting past. It can be stopped, and stops under the pointer. */
function Tape({ quotes, asOf }: { quotes: Quote[]; asOf: string }) {
  const [running, setRunning] = useState(true)
  // rendered twice, so that the loop has no visible seam; the tables below hold the same figures
  const strip = [...quotes, ...quotes]
  return (
    <div className="group flex h-11 items-center overflow-hidden rounded-lg border border-border bg-surface text-[13px]">
      <p className="num flex h-full shrink-0 items-center border-r border-border px-4 text-xs text-text-faint">Closes of {asOf}</p>
      <div className="min-w-0 flex-1 overflow-hidden [mask-image:linear-gradient(90deg,transparent,#000_5%,#000_95%,transparent)]" aria-hidden="true">
        <div className={`flex w-max animate-marquee group-hover:[animation-play-state:paused] ${running ? '' : '[animation-play-state:paused]'}`}>
          {strip.map((q, i) => (
            <span key={`${q.symbol}${i}`} className="num flex items-baseline gap-2 whitespace-nowrap px-5">
              <span className="font-medium">{q.symbol}</span>
              <span className="text-text-muted">{price(q.close)}</span>
              <span className={signClass(q.change)}>{pct(q.change, 2, true)}</span>
            </span>
          ))}
        </div>
      </div>
      <button type="button" onClick={() => setRunning(!running)} aria-label={running ? 'Pause the price strip' : 'Play the price strip'}
        className="flex h-full shrink-0 items-center border-l border-border px-3.5 text-text-faint hover:bg-surface-2 hover:text-text">
        <Icon name={running ? 'pause' : 'play'} />
      </button>
    </div>
  )
}

function Breadth({ rows }: { rows: { symbol: string; r: number }[] }) {
  const up = rows.filter((x) => x.r > 0).length
  return (
    <figure className="space-y-2">
      <Legend items={[{ label: 'Rose over 5 days', color: colors.positive, kind: 'bar' }, { label: 'Fell over 5 days', color: colors.negative, kind: 'bar' }]} />
      <div className="h-72" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid {...grid} vertical={false} />
            <XAxis dataKey="symbol" {...axis} interval={0} angle={-50} textAnchor="end" height={62} />
            <YAxis {...axis} width={60} tickFormatter={(v: number) => pct(v, 0)} label={axisTitle('5-day return', 'insideLeft')} />
            <Tooltip {...tooltip} formatter={(v) => [pct(Number(v), 2, true), '5-day return']} />
            <ReferenceLine y={0} stroke={colors.borderStrong} />
            <Bar dataKey="r" name="5-day return" radius={[2, 2, 0, 0]} {...animate}>
              {rows.map((x) => <Cell key={x.symbol} fill={x.r >= 0 ? colors.positive : colors.negative} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="mt-1 text-xs text-text-faint">
        {up} of {rows.length} assets rose over the last five trading days
        {rows.length > 0 && `; best ${rows[0]!.symbol} ${pct(rows[0]!.r, 1, true)}, worst ${rows.at(-1)!.symbol} ${pct(rows.at(-1)!.r, 1, true)}`}.
      </figcaption>
    </figure>
  )
}

export function Overview() {
  const overview = useOverview()
  const signals = useSignals()
  const scan = useAnomalyScan('moderate', 30)
  const o = overview.data
  const latest = o?.latest_backtest
  const run = useBacktest(latest?.run_id)

  const byCategory = (scan.data?.alerts ?? []).reduce<Record<string, number>>(
    (m, a) => ({ ...m, [a.category]: (m[a.category] ?? 0) + 1 }), {},
  )
  const breadth = (signals.data?.signals ?? [])
    .flatMap((s) => (s.change_5d === null || s.change_5d === undefined ? [] : [{ symbol: s.symbol, r: s.change_5d }]))
    .sort((a, b) => b.r - a.r)
  const model = o?.model_summary
  const counts = o?.signal_counts

  if (overview.isError) {
    return <Page><PageHeader title="Overview" /><ErrorState error={overview.error} /></Page>
  }

  return (
    <Page>
      <PageHeader
        title="Overview"
        subtitle={<>The state of the research environment: data coverage, the active model, today's decisions and alerts, and the latest backtest. Daily data as of <span className="num">{o?.data_as_of ?? '…'}</span>.</>}
      />

      {signals.data && signals.data.signals.length > 0 && (
        <Tape asOf={signals.data.meta.data_as_of ?? '–'}
          quotes={signals.data.signals.map((s) => ({ symbol: s.symbol, close: s.entry_reference_price, change: s.change_1d }))} />
      )}

      {!o ? <Skeleton className="h-44" /> : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
          <Kpi label="Assets covered" nature="historical" foot={<>Daily bars to <span className="num">{o.data_as_of ?? '–'}</span></>}>
            <p className={BIG}><CountUp value={o.universe_size} /></p>
          </Kpi>
          <Kpi label="Decisions today" nature="model_estimate" foot={counts ? 'Simulated decisions; nothing is executed.' : 'No active model.'}>
            {counts ? (
              <dl className="flex justify-between gap-2">
                {([['BUY', 'Buy'], ['SELL', 'Sell'], ['HOLD', 'Hold'], ['NO_TRADE', 'No trade']] as const).map(([d, name]) => (
                  <div key={d} className="flex flex-col-reverse whitespace-nowrap">
                    <dt className="mt-1.5 text-[11.5px] text-text-faint">{name}</dt>
                    <dd className={`num text-[28px] font-semibold leading-none tracking-[-0.02em] ${counts[d] ? '' : 'text-neutral'}`}><CountUp value={counts[d] ?? 0} /></dd>
                  </div>
                ))}
              </dl>
            ) : <p className="text-sm text-text-faint">Not available</p>}
          </Kpi>
          <Kpi label="Alerts, last 30 days" nature="model_estimate" foot="Episodes at moderate or above (score 40+). Not proof of manipulation.">
            {scan.data ? (
              <div className="flex flex-wrap items-center gap-x-2 gap-y-2">
                <span className={`${BIG} w-full`}><CountUp value={scan.data.alerts.length} /></span>
                {(['CRITICAL', 'HIGH', 'MODERATE'] as const).map((c) => byCategory[c] ? <span key={c} className="inline-flex items-center gap-1"><CategoryBadge category={c} /><span className="num text-xs">{byCategory[c]}</span></span> : null)}
              </div>
            ) : <Skeleton className="h-6" />}
          </Kpi>
          <Kpi label="Active model" nature="model_estimate" foot={model ? <span className="num">{model.version}</span> : undefined}>
            {model ? (
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xl font-semibold tracking-[-0.01em]">{model.model_type === 'xgb' ? 'XGBoost' : 'Logistic regression'}</span>
                <ReliabilityBadge reliable={model.is_reliable} />
              </div>
            ) : <p className="text-sm text-text-faint">No active model</p>}
          </Kpi>
          <Kpi label="Latest backtest" nature="simulated" foot={latest ? <><span className="num mb-1 block text-text-muted">Benchmark {pct(latest.benchmark_total_return, 1, true)}</span><span className="num">{latest.start} → {latest.end}</span>{latest.includes_test_period && ' · includes the test period'}</> : undefined}>
            {latest ? (
              <p className={BIG}>
                <CountUp value={latest.total_return ?? 0} format={(v) => pct(v, 1, true)} />
              </p>
            ) : <p className="text-sm text-text-faint">No completed run yet</p>}
          </Kpi>
        </div>
      )}

      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        <Card title="Market breadth" nature="historical" description="Each asset's return over the last five trading days, from stored daily closes.">
          {signals.isError ? <ErrorState error={signals.error} />
            : !signals.data ? <Skeleton className="h-72" />
            : breadth.length === 0 ? <Empty>No recent returns available.</Empty>
            : <Breadth rows={breadth} />}
        </Card>
        <Card title="Latest backtest" nature="simulated"
        description={latest ? <>{latest.name} · <span className="num">{latest.start} → {latest.end}</span> · {latest.n_trades ?? 0} trades</> : 'Simulated strategy equity against its benchmark.'}
        actions={<Link to={latest ? `${APP}/backtesting/${latest.run_id}` : `${APP}/backtesting`} className="text-xs text-text-muted underline-offset-4 hover:text-text hover:underline">{latest ? 'Open run' : 'Run a backtest'}</Link>}>
        {!o ? <Skeleton className="h-40" />
          : !latest ? (
            <div className="flex items-center gap-2 py-6 text-sm text-text-faint">
              <Icon name="backtesting" /> No completed backtest yet. Runs appear here once one finishes.
            </div>
          )
          : run.isError ? <ErrorState error={run.error} />
          : !run.data ? <Skeleton className="h-40" />
          : (
            <>
              {latest.includes_test_period && <div className="mb-2"><StatusBadge status="TEST PERIOD" title={`This run reaches past ${DEVELOPMENT_END}, into the locked test period.`} /></div>}
              <SeriesChart
                height={268}
                log
                data={run.data.equity_curve.map((p) => ({ date: p.date, equity: p.equity, benchmark: p.benchmark_equity ?? null }))}
                series={[{ key: 'equity', label: 'Strategy (simulated)', color: colors.info }, { key: 'benchmark', label: 'Buy-and-hold benchmark', color: colors.neutral, dashed: true }]}
                yLabel="Portfolio value (log scale)"
                format={(v) => `$${Math.round(v / 1000)}k`}
                summary={`Log scale. Strategy ${pct(latest.total_return, 1, true)} vs benchmark ${pct(latest.benchmark_total_return, 1, true)}; Sharpe ${num(latest.sharpe, 2)}, max drawdown ${pct(latest.max_drawdown, 1)}.`}
              />
            </>
          )}
        <p className="mt-2 text-[11px] text-text-faint">Simulated results on historical data; they do not predict future performance.</p>
      </Card>
      </div>

      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 xl:grid-cols-2">
        <Card title="Signals" nature="model_estimate" info={TERMS.probability} description="Latest estimate and decision for each asset, highest probability of up first."
          actions={<Link to={`${APP}/decisions`} className="text-xs text-text-muted underline-offset-4 hover:text-text hover:underline">Decision details</Link>} flush>
          {signals.isError ? <div className="p-4"><ErrorState error={signals.error} /></div>
            : !signals.data ? <div className="p-4"><Skeleton className="h-40" /></div>
            : (
              <div className="max-h-[330px] overflow-auto">
                <Table label="Signals" scroll={false}>
                  <THead sticky><Th first>Asset</Th><Th>Direction probabilities, next 5 days</Th><Th className="pr-5">Decision</Th></THead>
                  <tbody>
                    {[...signals.data.signals].sort((a, b) => b.probabilities.up - a.probabilities.up).map((s) => (
                      <Tr key={s.symbol}>
                        <Td first className="font-medium"><Link to={assetPath(s.symbol)} className="underline-offset-4 hover:underline">{s.symbol}</Link></Td>
                        <Td><ProbabilityBar p={s.probabilities} compact /></Td>
                        <Td className="pr-5"><DecisionBadge decision={s.decision as Decision} /></Td>
                      </Tr>
                    ))}
                  </tbody>
                </Table>
              </div>
            )}
        </Card>
        <Card title="Recent anomaly alerts" nature="model_estimate" info={TERMS.sas} description={`Highest-scoring episodes peaking in the last ${o?.alert_days ?? 30} days.`}
          actions={<Link to={`${APP}/surveillance`} className="text-xs text-text-muted underline-offset-4 hover:text-text hover:underline">All alerts</Link>} flush>
          {!o ? <div className="p-4"><Skeleton className="h-40" /></div>
            : o.top_alerts.length === 0 ? <Empty>No alerts at MODERATE or above in this period.</Empty>
            : (
              <Table label="Recent anomaly alerts">
                <THead><Th first>Asset</Th><Th>Peak day</Th><Th>Anomaly score</Th><Th className="pr-5">Pattern</Th></THead>
                <tbody>
                  {o.top_alerts.map((a) => (
                    <Tr key={`${a.symbol}${a.detection_date}`}>
                      <Td first className="font-medium"><Link to={`${APP}/surveillance/${a.symbol}`} className="underline-offset-4 hover:underline">{a.symbol}</Link></Td>
                      <Td className="num text-text-muted">{a.detection_date}</Td>
                      <Td><SASBadge score={a.score} category={a.category} /></Td>
                      <Td className="pr-5 text-xs text-text-muted">{PATTERN_SHORT[a.pattern_label] ?? a.pattern_label}</Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            )}
        </Card>
      </div>

      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 xl:grid-cols-2">
        <Card title="Data health" nature="historical" description="Latest ingest report of every asset, added up.">
          {!o ? <Skeleton className="h-32" /> : !o.data_quality ? <Empty>No ingest reports yet.</Empty> : (
            <dl className="space-y-2 text-[13px]">
              <div className="flex justify-between gap-2"><dt className="text-text-muted">Assets with a report</dt><dd className="num">{o.data_quality.assets_reported} / {o.universe_size}</dd></div>
              <div className="flex justify-between gap-2"><dt className="text-text-muted">Bars stored</dt><dd className="num">{o.data_quality.rows_stored.toLocaleString()}</dd></div>
              <div className="flex justify-between gap-2" title="Bars that failed validation and were not stored">
                <dt className="text-text-muted">Rejected / duplicates / gaps</dt>
                <dd className="num">{o.data_quality.rejected} / {o.data_quality.duplicates} / {o.data_quality.gaps}</dd>
              </div>
              <div className="flex justify-between gap-2" title="Stored, but marked by a quality rule (for example zero volume)">
                <dt className="text-text-muted">Flagged bars</dt><dd className="num">{o.data_quality.flagged_bars}</dd>
              </div>
              <div className="flex justify-between gap-2"><dt className="text-text-muted">Last ingest</dt><dd className="num">{o.data_quality.last_ingest?.slice(0, 10) ?? '–'}</dd></div>
              <div className="flex justify-between gap-2">
                <dt className="text-text-muted">Snapshot</dt>
                <dd className="num">{o.data_quality.snapshots.map((h) => h.slice(0, 8)).join(', ') || 'Not available'}</dd>
              </div>
              <div className="border-t border-border pt-2">
                {o.data_quality.stale_assets.length === 0
                  ? <p className="flex items-center gap-1.5 text-xs text-text"><Icon name="check" className="size-3.5" />Every asset is up to date.</p>
                  : <p className="flex flex-wrap items-center gap-1.5 text-xs"><StatusBadge status="STALE DATA" title="Last bar more than 5 days before the newest bar" />{o.data_quality.stale_assets.join(', ')}</p>}
              </div>
            </dl>
          )}
        </Card>
        <Card title="Model health" nature="model_estimate" info={TERMS.reliability}>
          {!o ? <Skeleton className="h-40" /> : !model ? <Empty>No active model. Train and activate one first.</Empty> : (
            <dl className="space-y-2.5 text-[13px]">
              <div className="flex justify-between gap-2"><dt className="text-text-muted">Reliability</dt><dd><ReliabilityBadge reliable={model.is_reliable} /></dd></div>
              <div className="flex justify-between gap-2"><dt className="text-text-muted">Calibration</dt><dd>{model.calibration_method ?? 'none'}</dd></div>
              <div className="flex justify-between gap-2"><dt className="text-text-muted">Horizon</dt><dd className="num">{model.horizon} trading days</dd></div>
              <div className="flex justify-between gap-2">
                <dt className="text-text-muted">ECE ({model.metrics_split === 'calib' ? 'calibration holdout' : model.metrics_split})</dt>
                <dd className={`num ${model.metrics.ece !== undefined && model.metrics.ece > 0.05 ? 'font-semibold' : ''}`}>{num(model.metrics.ece, 4)} <span className="text-text-faint">/ ≤ 0.05</span></dd>
              </div>
              <div className="flex justify-between gap-2"><dt className="text-text-muted">Skill vs climatology</dt><dd className="num">{num(model.metrics.log_loss_skill, 4)}</dd></div>
              <div className="flex justify-between gap-2"><dt className="text-text-muted">Development data ends</dt><dd className="num">{DEVELOPMENT_END}</dd></div>
              <p className="border-t border-border pt-2.5 text-xs text-text-faint">
                {model.is_reliable
                  ? 'The model passed the reliability rule, so its probabilities can drive decisions.'
                  : 'The model failed the reliability rule, so every decision is NO TRADE.'}{' '}
                <Link to={`${APP}/predictions`} className="text-text-muted underline-offset-4 hover:text-text hover:underline">Evaluation details</Link>
              </p>
              {o.notes.length > 0 && <ul className="text-xs text-text-muted">{o.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
            </dl>
          )}
        </Card>
      </div>
    </Page>
  )
}
