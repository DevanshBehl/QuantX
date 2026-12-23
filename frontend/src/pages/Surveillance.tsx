import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import { PriceChart, type Marker } from '../charts/PriceChart'
import { SasTimeline } from '../charts/SasTimeline'
import { Page } from '../components/layout/Page'
import { PageHeader } from '../components/layout/PageHeader'
import { Badge, CategoryBadge, type Category } from '../components/ui/Badges'
import { Card } from '../components/ui/Card'
import { InlineField } from '../components/ui/Controls'
import { Icon } from '../components/ui/Icon'
import { MetricGrid, MetricValue } from '../components/ui/Metric'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { Table, Td, Th, THead, Tr } from '../components/ui/Table'
import { useAnomalies, useAnomalyScan, useAssets, useOhlcv } from '../hooks/useApi'
import { addDays, signed } from '../lib/format'
import { ANOMALY_LIMITATION, LABEL_SOURCES, PATTERN_SHORT, PATTERNS, RULE_NAMES, RULES, TERMS } from '../lib/glossary'
import { CATEGORY_BAR } from '../lib/status'
import type { Alert, LayerScores } from '../services/endpoints'
import { APP, assetPath } from './registry'

type MinCategory = 'moderate' | 'high' | 'critical'
const LOOKBACKS = [
  { label: 'the last 30 days', days: 30 },
  { label: 'the last 90 days', days: 90 },
  { label: 'the last year', days: 365 },
  { label: 'the last 3 years', days: 1095 },
  { label: 'all history', days: 3650 },
] as const
const NO_DATES: string[] = []
const NO_SERIES = {}
const NO_OVERLAYS: never[] = []
const NO_PANES = { rsi: false, macd: false }
const RANK: Record<Category, number> = { LOW: 0, MODERATE: 1, HIGH: 2, CRITICAL: 3 }
const key = (a: Alert) => `${a.symbol}|${a.detection_date}`

function LayerBars({ layers, weights }: { layers: LayerScores | null | undefined; weights: LayerScores | undefined }) {
  const rows = [
    { k: 'statistical', label: 'Statistical outliers', sub: 'robust z-scores of return, volume and range' },
    { k: 'rules', label: 'Pattern rules', sub: 'share of the six pump-and-dump rules that fired, weighted' },
    { k: 'isolation_forest', label: 'Isolation Forest', sub: 'how isolated the day is among the last three years' },
  ] as const
  if (!layers) return <p className="text-xs text-text-faint">Layer scores are not available for this alert.</p>
  return (
    <ul className="space-y-4">
      {rows.map((r, i) => {
        const v = layers[r.k]
        const w = weights?.[r.k]
        const points = v !== null && v !== undefined && w !== null && w !== undefined ? v * w * 100 : null
        return (
          <li key={r.k}>
            <div className="flex items-baseline justify-between gap-3 text-xs">
              <span>
                <span className="font-medium text-text">{r.label}</span>
                <span className="block text-[11px] text-text-faint">{r.sub}</span>
              </span>
              <span className="num shrink-0 text-right">
                {points === null ? 'not available' : <>+{points.toFixed(1)} <span className="text-text-faint">points</span></>}
                {v !== null && v !== undefined && w !== null && w !== undefined && (
                  <span className="block text-[10.5px] text-text-faint">{v.toFixed(2)} × weight {w.toFixed(2)}</span>
                )}
              </span>
            </div>
            <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-surface-2" aria-hidden="true">
              <div className="h-full animate-grow-x rounded-full bg-info/80" style={{ width: `${(v ?? 0) * 100}%`, animationDelay: `${i * 80}ms` }} />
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
      date: a.detection_date, label: `Anomaly ${a.score.toFixed(0)}`, severe: a.category === 'HIGH' || a.category === 'CRITICAL',
    })),
    [timeline.data],
  )
  return (
    <div className="space-y-5 animate-slide-left">
      <Card
        title={`${alert.symbol} · ${alert.detection_date}`}
        nature="model_estimate"
        description={alert.episode ? `Episode from ${alert.episode.start} to ${alert.episode.end}: ${alert.episode.days} days at moderate or above` : 'Single-day alert'}
        actions={<Link to={assetPath(alert.symbol)} className="text-xs text-accent hover:underline">Open in Asset Research →</Link>}
      >
        <div className="flex items-baseline gap-3">
          <span className="num text-3xl font-semibold tracking-tight">{alert.score.toFixed(1)}</span>
          <span className="text-xs text-text-faint">anomaly score out of 100</span>
          <CategoryBadge category={alert.category} />
        </div>
        <p className="mt-3 text-xs text-text-muted">
          <span className="text-text-faint">Pattern: </span>
          {PATTERNS[alert.pattern_label] ?? alert.pattern_label}
        </p>
      </Card>

      <Card title="What made up the score" info={TERMS.layers} description="Each detector's 0–1 score multiplied by its weight; the points add up to the anomaly score.">
        <LayerBars layers={alert.layers} weights={weights} />
      </Card>

      <Card title="How unusual the day was" info={TERMS.zScore} description="Compared with this asset's own recent history. Values beyond ±3 are highlighted.">
        <MetricGrid cols={3}>
          <MetricValue label="Daily return" value={signed(ind.z_ret)} tone={z(ind.z_ret)} hint="z-score of the day's return" />
          <MetricValue label="Volume" value={signed(ind.z_vol)} tone={z(ind.z_vol)} hint="z-score of the day's volume" />
          <MetricValue label="High-low range" value={signed(ind.z_range)} tone={z(ind.z_range)} hint="z-score of the day's price range" />
          <MetricValue label="5-day return" value={signed(ind.z_ret5)} tone={z(ind.z_ret5)} hint="z-score of the 5-day return" />
          <MetricValue label="Volume vs normal" value={ind.vol_ratio === null || ind.vol_ratio === undefined ? '–' : `${ind.vol_ratio.toFixed(1)}×`} hint="Volume divided by its 60-day median" />
          <MetricValue label="Isolation Forest rank" value={ind.if_percentile === null || ind.if_percentile === undefined ? '–' : `${(ind.if_percentile * 100).toFixed(1)}%`} hint={TERMS.isolationForest} />
        </MetricGrid>
      </Card>

      <Card title="Pattern rules" description={`${fired.size} of ${RULES.length} rules fired on the detection day.`}>
        <ul className="space-y-2.5">
          {RULES.map((r) => (
            <li key={r.id} className="flex gap-2.5 text-xs">
              <span className={`mt-0.5 flex size-4 items-center justify-center rounded-full ${fired.has(r.id) ? 'bg-warning/15 text-warning' : 'bg-surface-2 text-text-faint'}`}>
                <Icon name={fired.has(r.id) ? 'check' : 'cross'} className="size-3" />
              </span>
              <span>
                <span className={fired.has(r.id) ? 'font-medium text-text' : 'text-text-faint'}>{r.name}</span>
                <span className="sr-only">{fired.has(r.id) ? ' (fired)' : ' (not fired)'}</span>
                <span className="block text-text-faint">{r.when}</span>
              </span>
            </li>
          ))}
        </ul>
      </Card>

      <Card title="Price around the alert" nature="historical" description="180 days before to 90 days after the detection day.">
        {bars.isError ? <ErrorState error={bars.error} />
          : !bars.data || !timeline.data ? <Skeleton className="h-60" />
          : bars.data.bars.length === 0 ? <Empty>No bars in this window.</Empty>
          : <PriceChart bars={bars.data.bars} dates={NO_DATES} series={NO_SERIES} overlays={NO_OVERLAYS} panes={NO_PANES} markers={markers} height={260} />}
      </Card>

      <Card title="Anomaly score over time" nature="model_estimate" info={TERMS.sas}>
        {timeline.isError ? <ErrorState error={timeline.error} />
          : !timeline.data ? <Skeleton className="h-48" />
          : <SasTimeline points={timeline.data.scores} cuts={cuts} highlight={alert.detection_date} />}
      </Card>

      <Card title="Explanation">
        <p className="text-[13px] leading-relaxed text-text-muted">{alert.explanation}</p>
        <dl className="mt-4 grid grid-cols-2 gap-4 border-t border-border pt-4 text-xs">
          <div><dt className="text-text-faint">Ground truth</dt><dd className="mt-0.5">{LABEL_SOURCES[alert.label_source] ?? alert.label_source}</dd></div>
          <div><dt className="text-text-faint">Detector version</dt><dd className="num mt-0.5">{alert.detector_version}</dd></div>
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
    <Page>
      <PageHeader title="Market Surveillance" nature="model_estimate"
        subtitle="Days whose price and volume behaved unusually for that asset, scored from 0 to 100 by the anomaly detector, with the evidence behind every alert.">
        <InlineField label="Asset">
          <select aria-label="Asset" value={sym ?? ''} onChange={(e) => navigate(e.target.value ? `${APP}/surveillance/${e.target.value}` : `${APP}/surveillance`)} className="h-8">
            <option value="">All assets</option>
            {assets.data?.map((a) => <option key={a.symbol} value={a.symbol}>{a.symbol}{a.name ? ` · ${a.name}` : ''}</option>)}
          </select>
        </InlineField>
        <InlineField label="Show">
          <select aria-label="Minimum category" value={minCat} onChange={(e) => setMinCat(e.target.value as MinCategory)} className="h-8">
            <option value="moderate">Moderate and above (40+)</option>
            <option value="high">High and above (65+)</option>
            <option value="critical">Critical only (85+)</option>
          </select>
        </InlineField>
        {!sym && (
          <InlineField label="Detected in">
            <select aria-label="Detected in" value={lookback} onChange={(e) => setLookback(Number(e.target.value))} className="h-8">
              {LOOKBACKS.map((l) => <option key={l.days} value={l.days}>{l.label}</option>)}
            </select>
          </InlineField>
        )}
      </PageHeader>

      <div role="note" className="flex gap-3 rounded-lg border border-warning/30 bg-warning/5 px-4 py-3 text-[13px] text-text-muted">
        <Icon name="info" className="mt-0.5 size-4 text-warning" />
        {ANOMALY_LIMITATION}
      </div>

      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-5 xl:grid-cols-[minmax(0,1fr)_420px]">
        <Card
          title={sym ? `Alerts for ${sym} (all history)` : 'Alerts across the universe'}
          nature="model_estimate"
          description={<>One alert per episode, shown on its peak day. Click a row to see its evidence. Data as of <span className="num">{asOf ?? '–'}</span>.</>}
          actions={
            <div className="flex gap-1.5">
              {(['CRITICAL', 'HIGH', 'MODERATE'] as const).map((c) => counts[c] ? <Badge key={c} tone={c === 'CRITICAL' ? 'negative' : c === 'HIGH' ? 'high' : 'warning'}>{counts[c]} {c}</Badge> : null)}
            </div>
          }
          flush
        >
          {source.isError ? <div className="p-5"><ErrorState error={source.error} /></div>
            : !source.data ? <div className="p-5"><Skeleton className="h-72" /></div>
            : alerts.length === 0 ? <Empty>No alerts at or above this category in this period. That is a normal outcome.</Empty>
            : (
              <div className="max-h-[680px] overflow-auto">
                <Table minWidth={720} label="Alerts">
                  <THead sticky>
                    <Th first>Asset</Th>
                    <Th>Peak day</Th>
                    <Th numeric title={TERMS.sas}>Anomaly score</Th>
                    <Th>Category</Th>
                    <Th>Pattern</Th>
                    <Th>Rules triggered</Th>
                    <Th numeric className="pr-5" title="Days in the episode at moderate or above">Days</Th>
                  </THead>
                  <tbody>
                    {alerts.map((a, i) => {
                      const on = !!current && key(a) === key(current)
                      return (
                        <Tr key={key(a)} index={i} selected={on} onClick={() => setSelected(key(a))}>
                          <Td first>
                            <button type="button" className="font-medium hover:text-accent" onClick={() => setSelected(key(a))}>{a.symbol}</button>
                          </Td>
                          <Td className="num text-text-muted">{a.detection_date}</Td>
                          <Td numeric>
                            <span className="inline-flex items-center gap-2">
                              {a.score.toFixed(0)}
                              <span className="h-1.5 w-10 overflow-hidden rounded-full bg-surface-2" aria-hidden="true">
                                <span className={`block h-full animate-grow-x rounded-full ${CATEGORY_BAR[a.category]}`} style={{ width: `${a.score}%` }} />
                              </span>
                            </span>
                          </Td>
                          <Td><CategoryBadge category={a.category} /></Td>
                          <Td className="text-xs text-text-muted">{PATTERN_SHORT[a.pattern_label] ?? a.pattern_label}</Td>
                          <Td>
                            <span className="flex flex-wrap gap-1">
                              {a.indicators.rules_fired.length === 0 ? <span className="text-xs text-text-faint">none</span>
                                : a.indicators.rules_fired.map((r) => (
                                  <span key={r} title={RULES.find((x) => x.id === r)?.when} className="rounded border border-border bg-surface-2 px-1.5 py-px text-[10.5px] text-text-muted">{RULE_NAMES[r] ?? r}</span>
                                ))}
                            </span>
                          </Td>
                          <Td numeric className="pr-5 text-text-muted">{a.episode?.days ?? 1}</Td>
                        </Tr>
                      )
                    })}
                  </tbody>
                </Table>
              </div>
            )}
        </Card>

        <aside aria-label="Alert evidence">
          {current ? <Evidence key={key(current)} alert={current} weights={weights} cuts={cuts} />
            : source.data && <Card title="Evidence"><Empty>Select an alert to see its evidence.</Empty></Card>}
        </aside>
      </div>
    </Page>
  )
}
