import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import { PriceChart, type Marker } from '../charts/PriceChart'
import { SasTimeline } from '../charts/SasTimeline'
import { PageHeader } from '../components/layout/PageHeader'
import { Badge, CategoryBadge, type Category } from '../components/ui/Badges'
import { Card } from '../components/ui/Card'
import { Icon } from '../components/ui/Icon'
import { MetricGrid, MetricValue } from '../components/ui/Metric'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { useAnomalies, useAnomalyScan, useAssets, useOhlcv } from '../hooks/useApi'
import { addDays, signed } from '../lib/format'
import { CATEGORY_BAR } from '../lib/status'
import { ANOMALY_LIMITATION, LABEL_SOURCES, PATTERNS, RULES } from '../lib/glossary'
import type { Alert, LayerScores } from '../services/endpoints'
import { APP, assetPath } from './registry'

type MinCategory = 'moderate' | 'high' | 'critical'
const LOOKBACKS = [
  { label: '30 days', days: 30 },
  { label: '90 days', days: 90 },
  { label: '1 year', days: 365 },
  { label: '3 years', days: 1095 },
  { label: 'All history', days: 3650 },
] as const
const NO_DATES: string[] = []
const NO_SERIES = {}
const NO_OVERLAYS: never[] = []
const NO_PANES = { rsi: false, macd: false }
const RANK: Record<Category, number> = { LOW: 0, MODERATE: 1, HIGH: 2, CRITICAL: 3 }
const key = (a: Alert) => `${a.symbol}|${a.detection_date}`

function LayerBars({ layers, weights }: { layers: LayerScores | null | undefined; weights: LayerScores | undefined }) {
  const rows = [
    { k: 'statistical', label: 'Robust statistics (Layer 1)' },
    { k: 'rules', label: 'Pattern rules (Layer 2)' },
    { k: 'isolation_forest', label: 'Isolation Forest (Layer 3)' },
  ] as const
  if (!layers) return <p className="text-xs text-text-faint">Layer scores are not available for this alert.</p>
  return (
    <ul className="space-y-2">
      {rows.map((r) => {
        const v = layers[r.k]
        const w = weights?.[r.k]
        return (
          <li key={r.k}>
            <div className="flex justify-between text-xs">
              <span className="text-text-muted">{r.label}</span>
              <span className="num">
                {v === null || v === undefined ? 'n/a' : v.toFixed(2)}
                {w !== null && w !== undefined && <span className="text-text-faint"> × {w.toFixed(2)}</span>}
              </span>
            </div>
            <div className="mt-1 h-1.5 rounded-sm bg-surface-2" aria-hidden="true">
              <div className="h-full rounded-sm bg-info/70" style={{ width: `${(v ?? 0) * 100}%` }} />
            </div>
          </li>
        )
      })}
    </ul>
  )
}

function Evidence({ alert, weights, cuts }: { alert: Alert; weights?: LayerScores; cuts: number[] }) {
  const ind = alert.indicators
  const fired = new Set(ind.rules_fired)
  const z = (v: number | null | undefined) => (v !== null && v !== undefined && Math.abs(v) >= 3 ? 'text-warning' : '')
  const window = useMemo(
    () => ({ start: addDays(alert.detection_date, -180), end: addDays(alert.detection_date, 90) }),
    [alert.detection_date],
  )
  const timeline = useAnomalies(alert.symbol, window.start, window.end)
  const bars = useOhlcv(alert.symbol, window.start, window.end)
  const markers = useMemo<Marker[]>(
    () => (timeline.data?.alerts ?? []).map((a) => ({
      date: a.detection_date, label: `SAS ${a.score.toFixed(0)}`, severe: a.category === 'HIGH' || a.category === 'CRITICAL',
    })),
    [timeline.data],
  )
  return (
    <div className="space-y-4">
      <Card
        title={`${alert.symbol} · ${alert.detection_date}`}
        nature="model_estimate"
        description={alert.episode ? `Episode ${alert.episode.start} → ${alert.episode.end} (${alert.episode.days} days above MODERATE)` : 'Single-day alert'}
        actions={<Link to={assetPath(alert.symbol)} className="text-xs text-accent hover:underline">Open in Asset Research</Link>}
      >
        <div className="flex items-baseline gap-3">
          <span className="num text-2xl font-semibold">{alert.score.toFixed(1)}</span>
          <span className="text-xs text-text-faint">SAS / 100</span>
          <CategoryBadge category={alert.category} />
        </div>
        <p className="mt-2 text-xs text-text-muted">
          <span className="text-text-faint">Pattern: </span>
          {PATTERNS[alert.pattern_label] ?? alert.pattern_label}
        </p>
      </Card>

      <Card title="Layer contributions" description="Each layer's 0–1 score × its weight in the SAS.">
        <LayerBars layers={alert.layers} weights={weights} />
      </Card>

      <Card title="Statistical features" description="Robust z-scores against each asset's own trailing history; |z| ≥ 3 highlighted.">
        <MetricGrid cols={3}>
          <MetricValue label="Return z" value={signed(ind.z_ret)} tone={z(ind.z_ret)} />
          <MetricValue label="Volume z" value={signed(ind.z_vol)} tone={z(ind.z_vol)} />
          <MetricValue label="Range z" value={signed(ind.z_range)} tone={z(ind.z_range)} />
          <MetricValue label="5-day return z" value={signed(ind.z_ret5)} tone={z(ind.z_ret5)} />
          <MetricValue label="Volume ratio" value={ind.vol_ratio === null || ind.vol_ratio === undefined ? '–' : `${ind.vol_ratio.toFixed(1)}×`} hint="Volume over its 60-day median" />
          <MetricValue label="IF percentile" value={ind.if_percentile === null || ind.if_percentile === undefined ? '–' : `${(ind.if_percentile * 100).toFixed(1)}%`} hint="Isolation Forest rank against the trailing three years" />
        </MetricGrid>
      </Card>

      <Card title="Pattern rules" description={`${fired.size} of ${RULES.length} fired on the detection day.`}>
        <ul className="space-y-1.5">
          {RULES.map((r) => (
            <li key={r.id} className="flex gap-2 text-xs">
              <span className={`mt-0.5 ${fired.has(r.id) ? 'text-warning' : 'text-text-faint'}`}>
                <Icon name={fired.has(r.id) ? 'check' : 'cross'} className="size-3.5" />
              </span>
              <span>
                <span className={fired.has(r.id) ? 'font-medium' : 'text-text-faint'}>{r.id} {r.name}</span>
                <span className="sr-only">{fired.has(r.id) ? ' (fired)' : ' (not fired)'}</span>
                <span className="block text-text-faint">{r.when}</span>
              </span>
            </li>
          ))}
        </ul>
      </Card>

      <Card title="Price around the alert" nature="historical" description="Daily candles and volume; arrows mark alerts in this window.">
        {bars.isError ? <ErrorState error={bars.error} />
          : !bars.data || !timeline.data ? <Skeleton className="h-60" />
          : bars.data.bars.length === 0 ? <Empty>No bars in this window.</Empty>
          : <PriceChart bars={bars.data.bars} dates={NO_DATES} series={NO_SERIES} overlays={NO_OVERLAYS} panes={NO_PANES} markers={markers} height={260} />}
      </Card>

      <Card title="SAS timeline" nature="model_estimate" description="180 days before to 90 days after detection.">
        {timeline.isError ? <ErrorState error={timeline.error} />
          : !timeline.data ? <Skeleton className="h-48" />
          : <SasTimeline points={timeline.data.scores} cuts={cuts} highlight={alert.detection_date} />}
      </Card>

      <Card title="Explanation">
        <p className="text-[13px] leading-relaxed text-text-muted">{alert.explanation}</p>
        <dl className="mt-3 grid grid-cols-2 gap-3 text-xs">
          <div><dt className="text-text-faint">Label source</dt><dd>{LABEL_SOURCES[alert.label_source] ?? alert.label_source}</dd></div>
          <div><dt className="text-text-faint">Detector</dt><dd className="num">{alert.detector_version}</dd></div>
        </dl>
      </Card>
    </div>
  )
}

export function Surveillance() {
  const { symbol } = useParams()
  const sym = symbol?.toUpperCase()
  const navigate = useNavigate()
  const [minCat, setMinCat] = useState<MinCategory>('moderate')
  const [lookback, setLookback] = useState<number>(365)
  // ?date=YYYY-MM-DD opens that alert (deep links, e.g. from the demo script)
  const [params] = useSearchParams()
  const [selected, setSelected] = useState<string | null>(sym && params.get('date') ? `${sym}|${params.get('date')}` : null)

  const assets = useAssets()
  const scan = useAnomalyScan(minCat, lookback)
  const perAsset = useAnomalies(sym ?? '')
  const source = sym ? perAsset : scan

  const alerts = useMemo(() => {
    const all: Alert[] = (sym ? perAsset.data?.alerts : scan.data?.alerts) ?? []
    const floor = RANK[minCat.toUpperCase() as Category]
    return all
      .filter((a) => RANK[a.category] >= floor)
      .sort((a, b) => (sym ? b.detection_date.localeCompare(a.detection_date) : b.score - a.score))
  }, [sym, perAsset.data, scan.data, minCat])
  const current = alerts.find((a) => key(a) === selected) ?? alerts[0]
  const counts = alerts.reduce<Record<string, number>>((m, a) => ({ ...m, [a.category]: (m[a.category] ?? 0) + 1 }), {})
  const weights = (sym ? perAsset.data : scan.data)?.layer_weights
  const cuts = (sym ? perAsset.data : scan.data)?.category_cuts ?? [40, 65, 85]
  const asOf = (sym ? perAsset.data : scan.data)?.meta.data_as_of

  return (
    <section className="space-y-4 p-5">
      <PageHeader
        title="Market Surveillance"
        nature="model_estimate"
        subtitle="Statistically unusual price-volume behaviour, scored 0–100 by the Suspicious Activity Score, with the evidence behind each alert."
      >
        <label className="flex items-center gap-1.5 text-xs text-text-faint">
          Asset
          <select value={sym ?? ''} onChange={(e) => navigate(e.target.value ? `${APP}/surveillance/${e.target.value}` : `${APP}/surveillance`)}>
            <option value="">All assets</option>
            {assets.data?.map((a) => <option key={a.symbol} value={a.symbol}>{a.symbol}</option>)}
          </select>
        </label>
        <label className="flex items-center gap-1.5 text-xs text-text-faint">
          Minimum category
          <select value={minCat} onChange={(e) => setMinCat(e.target.value as MinCategory)}>
            <option value="moderate">MODERATE (40+)</option>
            <option value="high">HIGH (65+)</option>
            <option value="critical">CRITICAL (85+)</option>
          </select>
        </label>
        {!sym && (
          <label className="flex items-center gap-1.5 text-xs text-text-faint">
            Detected in
            <select value={lookback} onChange={(e) => setLookback(Number(e.target.value))}>
              {LOOKBACKS.map((l) => <option key={l.days} value={l.days}>last {l.label}</option>)}
            </select>
          </label>
        )}
      </PageHeader>

      <div role="note" className="flex gap-2 rounded-md border border-warning/30 bg-warning/5 px-3 py-2 text-xs text-text-muted">
        <Icon name="info" className="mt-px size-3.5 text-warning" />
        {ANOMALY_LIMITATION}
      </div>

      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_400px]">
        <Card
          title={sym ? `Alerts for ${sym} (all history)` : 'Alerts across the universe'}
          nature="model_estimate"
          description={
            <>
              One alert per episode, at its peak day · data as of <span className="num">{asOf ?? '–'}</span>
            </>
          }
          actions={
            <div className="flex gap-1.5">
              {(['CRITICAL', 'HIGH', 'MODERATE'] as const).map((c) => counts[c] ? <Badge key={c} tone={c === 'CRITICAL' ? 'negative' : c === 'HIGH' ? 'high' : 'warning'}>{counts[c]} {c}</Badge> : null)}
            </div>
          }
          flush
        >
          {source.isError ? <div className="p-4"><ErrorState error={source.error} /></div>
            : !source.data ? <div className="p-4"><Skeleton className="h-72" /></div>
            : alerts.length === 0 ? <Empty>No alerts at or above this category in this period. That is a normal outcome.</Empty>
            : (
              <div className="max-h-[640px] overflow-auto">
                <table className="w-full min-w-[640px] whitespace-nowrap text-[13px]">
                  <thead className="sticky top-0 bg-surface text-left text-[11px] text-text-faint">
                    <tr className="border-b border-border">
                      <th scope="col" className="px-4 py-2 font-medium">Asset</th>
                      <th scope="col" className="px-2 py-2 font-medium">Detected</th>
                      <th scope="col" className="px-2 py-2 text-right font-medium">SAS</th>
                      <th scope="col" className="px-2 py-2 font-medium">Category</th>
                      <th scope="col" className="px-2 py-2 font-medium">Pattern</th>
                      <th scope="col" className="px-2 py-2 font-medium">Rules</th>
                      <th scope="col" className="px-4 py-2 text-right font-medium">Days</th>
                    </tr>
                  </thead>
                  <tbody>
                    {alerts.map((a) => {
                      const on = current && key(a) === key(current)
                      return (
                        <tr
                          key={key(a)}
                          aria-selected={on}
                          className={`cursor-pointer border-b border-border/60 ${on ? 'bg-accent-soft/60' : 'hover:bg-surface-2'}`}
                          onClick={() => setSelected(key(a))}
                        >
                          <td className="px-4 py-1.5">
                            <button type="button" className="font-medium hover:text-accent" onClick={() => setSelected(key(a))}>
                              {a.symbol}
                            </button>
                          </td>
                          <td className="num px-2 py-1.5 text-text-muted">{a.detection_date}</td>
                          <td className="num px-2 py-1.5 text-right">
                            <span className="inline-flex items-center gap-1.5">
                              {a.score.toFixed(0)}
                              <span className="h-1 w-8 rounded-sm bg-surface-2" aria-hidden="true">
                                <span className={`block h-full rounded-sm ${CATEGORY_BAR[a.category]}`} style={{ width: `${a.score}%` }} />
                              </span>
                            </span>
                          </td>
                          <td className="px-2 py-1.5"><CategoryBadge category={a.category} /></td>
                          <td className="px-2 py-1.5 text-xs text-text-muted">{a.pattern_label === 'NONE' ? '–' : a.pattern_label.replaceAll('_', ' ').toLowerCase()}</td>
                          <td className="num px-2 py-1.5 text-xs text-text-muted">{a.indicators.rules_fired.join(' ') || '–'}</td>
                          <td className="num px-4 py-1.5 text-right text-text-muted">{a.episode?.days ?? 1}</td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
        </Card>

        <aside aria-label="Alert evidence">
          {current ? <Evidence alert={current} weights={weights} cuts={cuts} />
            : source.data && <Card title="Evidence"><Empty>Select an alert to see its evidence.</Empty></Card>}
        </aside>
      </div>
    </section>
  )
}
