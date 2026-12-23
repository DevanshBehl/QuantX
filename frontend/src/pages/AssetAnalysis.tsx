import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { PriceChart, type Marker, type Overlay } from '../charts/PriceChart'
import { Page } from '../components/layout/Page'
import { PageHeader } from '../components/layout/PageHeader'
import { CategoryBadge, ReliabilityBadge, StatusBadge } from '../components/ui/Badges'
import { Card } from '../components/ui/Card'
import { InlineField, Segmented, Toggle } from '../components/ui/Controls'
import { MetricGrid, MetricValue } from '../components/ui/Metric'
import { ProbabilityBar } from '../components/ui/ProbabilityBar'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { useAnomalies, useAssets, useDataQuality, useIndicators, useOhlcv, usePrediction, useRisk } from '../hooks/useApi'
import { num, pct, price, signClass, yearsBefore } from '../lib/format'
import { TERMS } from '../lib/glossary'
import { series as palette } from '../theme/tokens'
import { APP, assetPath } from './registry'

const RANGES = [
  { value: '6M', label: '6 months', years: 0.5 },
  { value: '1Y', label: '1 year', years: 1 },
  { value: '3Y', label: '3 years', years: 3 },
  { value: '5Y', label: '5 years', years: 5 },
  { value: 'All', label: 'All', years: 0 },
] as const
type Range = (typeof RANGES)[number]['value']
const KIND: Record<string, string> = { equity: 'Stock', etf: 'Exchange-traded fund', crypto: 'Cryptocurrency', index: 'Index' }

export function AssetAnalysis() {
  const { symbol = 'SPY' } = useParams()
  const sym = symbol.toUpperCase()
  const navigate = useNavigate()
  const [range, setRange] = useState<Range>('1Y')
  const [overlays, setOverlays] = useState<Overlay[]>(['sma'])
  const [rsiOn, setRsi] = useState(true)
  const [macdOn, setMacd] = useState(true)
  const [showAlerts, setShowAlerts] = useState(true)

  const assets = useAssets()
  const asset = assets.data?.find((a) => a.symbol === sym)
  const years = RANGES.find((r) => r.value === range)?.years ?? 1
  const start = asset?.last_date && years ? yearsBefore(asset.last_date, years) : undefined
  const ohlcv = useOhlcv(sym, start)
  const ind = useIndicators(sym, start)
  const quality = useDataQuality(sym)
  const risk = useRisk(sym)
  const prediction = usePrediction(sym)
  const anomalies = useAnomalies(sym, start)
  const alerts = useMemo(() => anomalies.data?.alerts ?? [], [anomalies.data])
  const markers = useMemo<Marker[]>(
    () => (showAlerts ? alerts.map((a) => ({ date: a.detection_date, label: `Anomaly ${a.score.toFixed(0)}`, severe: a.category === 'CRITICAL' || a.category === 'HIGH' })) : []),
    [alerts, showAlerts],
  )

  const bars = ohlcv.data?.bars
  const dates = useMemo(() => (ind.data?.series.date ?? []) as string[], [ind.data])
  const series = useMemo(() => (ind.data?.series ?? {}) as Record<string, (number | null)[]>, [ind.data])
  const panes = useMemo(() => ({ rsi: rsiOn, macd: macdOn }), [rsiOn, macdOn])
  const last = bars?.at(-1)
  const prev = bars?.at(-2)
  const change = last && prev ? last.close / prev.close - 1 : null
  const rsiNow = series.rsi_14?.at(-1) ?? null
  const flip = (o: Overlay) => setOverlays((cur) => (cur.includes(o) ? cur.filter((x) => x !== o) : [...cur, o]))

  return (
    <Page>
      <PageHeader
        title={`${sym}${asset?.name ? ` · ${asset.name}` : ''}`}
        nature="historical"
        subtitle={asset ? <>{KIND[asset.asset_type] ?? asset.asset_type} · {asset.bars.toLocaleString()} daily bars from <span className="num">{asset.first_date}</span> to <span className="num">{asset.last_date}</span></> : undefined}
      >
        <InlineField label="Asset">
          <select id="asset-select" aria-label="Asset" value={sym} onChange={(e) => navigate(assetPath(e.target.value))} className="h-8">
            {(assets.data ?? [{ symbol: sym, name: '' }]).map((a) => (
              <option key={a.symbol} value={a.symbol}>{a.symbol}{a.name ? ` · ${a.name}` : ''}</option>
            ))}
          </select>
        </InlineField>
        <Segmented label="Date range" options={RANGES} value={range} onChange={setRange} />
      </PageHeader>

      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
        <Card
          title="Price, volume and indicators"
          nature="historical"
          description={last ? <>Daily bars, last bar <span className="num">{last.date}</span>. Gaps are shown as gaps, never filled.</> : 'Daily bars'}
          actions={
            <div role="group" aria-label="Indicators" className="flex flex-wrap gap-1.5">
              <Toggle on={overlays.includes('sma')} onClick={() => flip('sma')} swatch={palette.sma20}>Moving averages 20/50</Toggle>
              <Toggle on={overlays.includes('ema')} onClick={() => flip('ema')} swatch={palette.ema12}>Exponential 12/26</Toggle>
              <Toggle on={overlays.includes('bb')} onClick={() => flip('bb')} swatch={palette.bollinger}>Bollinger Bands</Toggle>
              <Toggle on={rsiOn} onClick={() => setRsi(!rsiOn)} swatch={palette.rsi}>RSI</Toggle>
              <Toggle on={macdOn} onClick={() => setMacd(!macdOn)} swatch={palette.macd}>MACD</Toggle>
              <Toggle on={showAlerts} onClick={() => setShowAlerts(!showAlerts)} swatch={palette.anomaly}>Anomaly alerts</Toggle>
            </div>
          }
        >
          {ohlcv.isError ? <ErrorState error={ohlcv.error} />
            : ind.isError ? <ErrorState error={ind.error} />
            : !bars || !ind.data ? <Skeleton className="h-[480px]" />
            : bars.length === 0 ? <Empty>No bars in this range.</Empty>
            : <PriceChart bars={bars} dates={dates} series={series} overlays={overlays} panes={panes} markers={markers} />}
        </Card>

        <div className="space-y-5">
          <Card title="Model estimate" nature="model_estimate" info={TERMS.probability}
            actions={<Link to={`${APP}/predictions/${sym}`} className="text-xs text-accent hover:underline">Details →</Link>}>
            {prediction.isError ? <ErrorState error={prediction.error} />
              : !prediction.data ? <Skeleton className="h-16" />
              : (
                <div className="space-y-3">
                  <ProbabilityBar p={prediction.data.probabilities} />
                  <div className="flex flex-wrap gap-1.5">
                    {prediction.data.status === 'ABSTAIN' && <StatusBadge status="ABSTAINED" title={prediction.data.abstain_reasons.join(', ')} />}
                    <ReliabilityBadge reliable={prediction.data.is_model_reliable} />
                  </div>
                  <p className="text-[11px] text-text-faint">For the next {prediction.data.horizon} trading days, as of <span className="num">{prediction.data.as_of}</span>.</p>
                </div>
              )}
          </Card>

          <Card title="Anomaly alerts" info={TERMS.sas} description="Moderate or higher, within the chart's date range." nature="model_estimate"
            actions={<Link to={`${APP}/surveillance/${sym}`} className="text-xs text-accent hover:underline">Investigate →</Link>}>
            {anomalies.isError ? <ErrorState error={anomalies.error} />
              : !anomalies.data ? <Skeleton className="h-16" />
              : alerts.length === 0 ? <p className="text-xs text-text-faint">No moderate-or-higher alerts in this range.</p>
              : (
                <ul className="divide-y divide-border/60">
                  {[...alerts].sort((a, b) => b.detection_date.localeCompare(a.detection_date)).slice(0, 5).map((a) => (
                    <li key={a.detection_date}>
                      <Link to={`${APP}/surveillance/${sym}?date=${a.detection_date}`} className="flex items-center justify-between py-2 text-xs hover:text-accent">
                        <span className="num text-text-muted">{a.detection_date}</span>
                        <span className="flex items-center gap-2"><span className="num">Score {a.score.toFixed(0)}</span><CategoryBadge category={a.category} /></span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
          </Card>

          <Card title="Key figures" nature="historical">
            <MetricGrid>
              <MetricValue label="Last close" value={price(last?.close)} />
              <MetricValue label="Change, 1 day" value={pct(change, 2, true)} tone={signClass(change)} />
              <MetricValue label="RSI (14 days)" value={num(rsiNow, 1)} hint="Relative Strength Index: above 70 overbought, below 30 oversold" />
              <MetricValue label="Average true range" value={price(risk.data?.atr)} hint={TERMS.atr} />
              <MetricValue label="Volatility, 20 days" value={pct(risk.data?.hv_20)} hint={TERMS.volatility} />
              <MetricValue label="Volatility, 60 days" value={pct(risk.data?.hv_60)} hint={TERMS.volatility} />
              <MetricValue label="Deepest drawdown" value={pct(risk.data?.max_drawdown_hist)} tone="text-negative" hint={TERMS.drawdown} />
              <MetricValue label="As of" value={last?.date ?? '–'} />
            </MetricGrid>
          </Card>

          <Card title="Data quality" nature="historical" info="From the latest ingest: rows stored, rows rejected by validation, duplicates removed and missing trading days.">
            {quality.isError ? <ErrorState error={quality.error} />
              : !quality.data ? <Skeleton className="h-24" />
              : (
                <MetricGrid>
                  <MetricValue label="Rows stored" value={quality.data.rows_stored.toLocaleString()} />
                  <MetricValue label="Rejected rows" value={quality.data.rejected.toLocaleString()} />
                  <MetricValue label="Duplicates removed" value={quality.data.duplicates.toLocaleString()} />
                  <MetricValue label="Missing days (gaps)" value={quality.data.gaps.toLocaleString()} />
                  <MetricValue label="Last ingest" value={quality.data.run_at.slice(0, 10)} />
                  <MetricValue label="Data snapshot" value={quality.data.snapshot_sha256?.slice(0, 8) ?? '–'} hint="The first characters of the snapshot's SHA-256 hash" />
                </MetricGrid>
              )}
          </Card>
        </div>
      </div>
    </Page>
  )
}
