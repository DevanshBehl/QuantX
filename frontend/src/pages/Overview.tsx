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
import { ProbabilityBar } from '../components/ui/ProbabilityBar'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { useAnomalyScan, useBacktest, useOverview, useSignals } from '../hooks/useApi'
import { num, pct } from '../lib/format'
import { DEVELOPMENT_END, PATTERN_SHORT, TERMS } from '../lib/glossary'
import { colors } from '../theme/tokens'
import type { DataNature } from '../theme/tokens'
import { APP, assetPath } from './registry'

/** One cell of the metric strip: label, value, its data nature and where it comes from. */
function Kpi({ label, nature, children, foot }: { label: string; nature: DataNature; children: React.ReactNode; foot?: React.ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col border-border p-4 [&:not(:last-child)]:border-b sm:[&:not(:last-child)]:border-r xl:[&:not(:last-child)]:border-b-0">
      <p className="text-xs font-medium text-text-muted">{label}</p>
      <div className="mt-2 min-h-8">{children}</div>
      {foot && <div className="mb-3 mt-1 text-[11.5px] leading-snug text-text-faint">{foot}</div>}
      <div className="mt-auto"><DataNatureBadge nature={nature} /></div>
    </div>
  )
}

function Breadth({ rows }: { rows: { symbol: string; r: number }[] }) {
  const up = rows.filter((x) => x.r > 0).length
  return (
    <figure className="space-y-2">
      <Legend items={[{ label: 'Rose over 5 days', color: colors.positive, kind: 'bar' }, { label: 'Fell over 5 days', color: colors.negative, kind: 'bar' }]} />
      <div className="h-60" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid {...grid} vertical={false} />
            <XAxis dataKey="symbol" {...axis} interval={0} angle={-50} textAnchor="end" height={62} />
            <YAxis {...axis} width={60} tickFormatter={(v: number) => pct(v, 0)} label={axisTitle('5-day return', 'insideLeft')} />
            <Tooltip {...tooltip} formatter={(v) => [pct(Number(v), 2, true), '5-day return']} />
            <ReferenceLine y={0} stroke={colors.borderStrong} />
            <Bar dataKey="r" name="5-day return" radius={[2, 2, 0, 0]} {...animate}>
              {rows.map((x) => <Cell key={x.symbol} fill={x.r >= 0 ? colors.positive : colors.negative} fillOpacity={0.75} />)}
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

      {!o ? <Skeleton className="h-32" /> : (
        <div className="grid overflow-hidden rounded-lg border border-border bg-surface sm:grid-cols-2 xl:grid-cols-5">
          <Kpi label="Assets covered" nature="historical" foot={<>Daily bars to <span className="num">{o.data_as_of ?? '–'}</span></>}>
            <p className="num text-2xl font-semibold leading-8">{o.universe_size}</p>
          </Kpi>
          <Kpi label="Decisions today" nature="model_estimate" foot={counts ? 'Simulated decisions; nothing is executed.' : 'No active model.'}>
            {counts ? (
              <dl className="flex justify-between gap-2">
                {([['BUY', 'Buy'], ['SELL', 'Sell'], ['HOLD', 'Hold'], ['NO_TRADE', 'No trade']] as const).map(([d, name]) => (
                  <div key={d} className="flex flex-col-reverse whitespace-nowrap">
                    <dt className="text-[11.5px] text-text-faint">{name}</dt>
                    <dd className={`num text-2xl font-semibold leading-8 ${counts[d] ? '' : 'text-text-faint'}`}>{counts[d] ?? 0}</dd>
                  </div>
                ))}
              </dl>
            ) : <p className="text-sm text-text-faint">Not available</p>}
          </Kpi>
          <Kpi label="Alerts, last 30 days" nature="model_estimate" foot="Episodes at moderate or above (score 40+). Not proof of manipulation.">
            {scan.data ? (
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="num mr-1 text-2xl font-semibold leading-8">{scan.data.alerts.length}</span>
                {(['CRITICAL', 'HIGH', 'MODERATE'] as const).map((c) => byCategory[c] ? <span key={c} className="inline-flex items-center gap-1"><CategoryBadge category={c} /><span className="num text-xs">{byCategory[c]}</span></span> : null)}
              </div>
            ) : <Skeleton className="h-6" />}
          </Kpi>
          <Kpi label="Active model" nature="model_estimate" foot={model ? <span className="num">{model.version}</span> : undefined}>
            {model ? (
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[15px] font-medium">{model.model_type === 'xgb' ? 'XGBoost' : 'Logistic regression'}</span>
                <ReliabilityBadge reliable={model.is_reliable} />
              </div>
            ) : <p className="text-sm text-text-faint">No active model</p>}
          </Kpi>
          <Kpi label="Latest backtest" nature="simulated" foot={latest ? <><span className="num">{latest.start} → {latest.end}</span>{latest.includes_test_period && ' · includes the test period'}</> : undefined}>
            {latest ? (
              <p className="num text-2xl font-semibold leading-8">
                {pct(latest.total_return, 1, true)}
                <span className="ml-2 text-xs font-normal text-text-faint">vs {pct(latest.benchmark_total_return, 1, true)} benchmark</span>
              </p>
            ) : <p className="text-sm text-text-faint">No completed run yet</p>}
          </Kpi>
        </div>
      )}

      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-4">
        <Card title="Market breadth" nature="historical" description="Each asset's return over the last five trading days, from stored daily closes.">
          {signals.isError ? <ErrorState error={signals.error} />
            : !signals.data ? <Skeleton className="h-60" />
            : breadth.length === 0 ? <Empty>No recent returns available.</Empty>
            : <Breadth rows={breadth} />}
        </Card>
        <Card title="Recent anomaly alerts" nature="model_estimate" info={TERMS.sas} description={`Highest-scoring episodes peaking in the last ${o?.alert_days ?? 30} days.`}
          actions={<Link to={`${APP}/surveillance`} className="text-xs text-accent hover:underline">All alerts</Link>} flush>
          {!o ? <div className="p-4"><Skeleton className="h-40" /></div>
            : o.top_alerts.length === 0 ? <Empty>No alerts at MODERATE or above in this period.</Empty>
            : (
              <div className="overflow-x-auto">
              <table className="w-full whitespace-nowrap text-[13px]">
                <thead className="bg-surface-2 text-left text-xs font-medium text-text-faint">
                  <tr className="border-b border-border">
                    <th scope="col" className="py-2.5 pl-5 pr-3 font-medium">Asset</th>
                    <th scope="col" className="px-3 py-2.5 font-medium">Peak day</th>
                    <th scope="col" className="px-3 py-2.5 font-medium">Anomaly score</th>
                    <th scope="col" className="px-3 py-2.5 font-medium">Pattern</th>
                  </tr>
                </thead>
                <tbody>
                  {o.top_alerts.map((a) => (
                    <tr key={`${a.symbol}${a.detection_date}`} className="border-b border-border/60 last:border-0 hover:bg-surface-2/70">
                      <td className="py-2 pl-5 pr-3 font-medium"><Link to={`${APP}/surveillance/${a.symbol}`} className="hover:text-accent">{a.symbol}</Link></td>
                      <td className="num px-3 py-2 text-text-muted">{a.detection_date}</td>
                      <td className="px-3 py-2"><SASBadge score={a.score} category={a.category} /></td>
                      <td className="px-3 py-2 pr-5 text-xs text-text-muted">{PATTERN_SHORT[a.pattern_label] ?? a.pattern_label}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            )}
        </Card>
        </div>

        <div className="space-y-4">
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
                  ? <p className="flex items-center gap-1.5 text-xs text-positive"><Icon name="check" className="size-3.5" />Every asset is up to date.</p>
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
                <dd className={`num ${model.metrics.ece !== undefined && model.metrics.ece > 0.05 ? 'text-warning' : ''}`}>{num(model.metrics.ece, 4)} <span className="text-text-faint">/ ≤ 0.05</span></dd>
              </div>
              <div className="flex justify-between gap-2"><dt className="text-text-muted">Skill vs climatology</dt><dd className="num">{num(model.metrics.log_loss_skill, 4)}</dd></div>
              <div className="flex justify-between gap-2"><dt className="text-text-muted">Development data ends</dt><dd className="num">{DEVELOPMENT_END}</dd></div>
              <p className="border-t border-border pt-2.5 text-xs text-text-faint">
                {model.is_reliable
                  ? 'The model passed the reliability rule, so its probabilities can drive decisions.'
                  : 'The model failed the reliability rule, so every decision is NO TRADE.'}{' '}
                <Link to={`${APP}/predictions`} className="text-accent hover:underline">Evaluation details</Link>
              </p>
              {o.notes.length > 0 && <ul className="text-xs text-warning">{o.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
            </dl>
          )}
        </Card>
        </div>
      </div>

      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-4 xl:grid-cols-2">
        <Card title="Signals" nature="model_estimate" info={TERMS.probability} description="Latest estimate and decision for each asset, highest probability of up first."
          actions={<Link to={`${APP}/decisions`} className="text-xs text-accent hover:underline">Decision details</Link>} flush>
          {signals.isError ? <div className="p-4"><ErrorState error={signals.error} /></div>
            : !signals.data ? <div className="p-4"><Skeleton className="h-40" /></div>
            : (
              <div className="max-h-[344px] overflow-auto">
                <table className="w-full whitespace-nowrap text-[13px]">
                  <thead className="sticky top-0 bg-surface-2 text-left text-xs font-medium text-text-faint">
                    <tr className="border-b border-border">
                      <th scope="col" className="py-2.5 pl-5 pr-3 font-medium">Asset</th>
                      <th scope="col" className="px-3 py-2.5 font-medium">Direction probabilities, next 5 days</th>
                      <th scope="col" className="px-3 py-2.5 font-medium">Decision</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...signals.data.signals].sort((a, b) => b.probabilities.up - a.probabilities.up).map((s) => (
                      <tr key={s.symbol} className="border-b border-border/60 last:border-0 hover:bg-surface-2/70">
                        <td className="py-2 pl-5 pr-3 font-medium"><Link to={assetPath(s.symbol)} className="hover:text-accent">{s.symbol}</Link></td>
                        <td className="px-3 py-2"><ProbabilityBar p={s.probabilities} compact /></td>
                        <td className="px-3 py-2 pr-5"><DecisionBadge decision={s.decision as Decision} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
        </Card>
      <Card title="Latest backtest" nature="simulated"
        description={latest ? <>{latest.name} · <span className="num">{latest.start} → {latest.end}</span> · {latest.n_trades ?? 0} trades</> : 'Simulated strategy equity against its benchmark.'}
        actions={<Link to={latest ? `${APP}/backtesting/${latest.run_id}` : `${APP}/backtesting`} className="text-xs text-accent hover:underline">{latest ? 'Open run' : 'Run a backtest'}</Link>}>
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
                height={232}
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

    </Page>
  )
}
