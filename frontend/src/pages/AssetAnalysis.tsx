import { useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'

import { Link } from 'react-router-dom'

import { PriceChart, type Marker, type Overlay } from '../charts/PriceChart'
import { PageHeader } from '../components/layout/PageHeader'
import { CategoryBadge, ReliabilityBadge, StatusBadge } from '../components/ui/Badges'
import { Card } from '../components/ui/Card'
import { ProbabilityBar } from '../components/ui/ProbabilityBar'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { useAnomalies, useAssets, useDataQuality, useIndicators, useOhlcv, usePrediction, useRisk } from '../hooks/useApi'
import { num, pct, price, signClass, yearsBefore } from '../lib/format'
import { APP, assetPath } from './registry'

const RANGES = [
  { label: '6M', years: 0.5 },
  { label: '1Y', years: 1 },
  { label: '3Y', years: 3 },
  { label: '5Y', years: 5 },
  { label: 'All', years: 0 },
] as const

function Toggle({ on, onClick, children }: { on: boolean; onClick: () => void; children: string }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onClick}
      className={`rounded-[5px] border px-2 py-0.5 text-xs ${on ? 'border-accent text-accent' : 'border-border text-text-muted hover:text-text'}`}
    >
      {children}
    </button>
  )
}

function Stat({ label, value, className = '' }: { label: string; value: string; className?: string }) {
  return (
    <div>
      <dt className="text-xs text-text-muted">{label}</dt>
      <dd className={`num text-sm ${className}`}>{value}</dd>
    </div>
  )
}

export function AssetAnalysis() {
  const { symbol = 'SPY' } = useParams()
  const sym = symbol.toUpperCase()
  const navigate = useNavigate()
  const [range, setRange] = useState<(typeof RANGES)[number]['label']>('1Y')
  const [overlays, setOverlays] = useState<Overlay[]>(['sma'])
  const [rsiOn, setRsi] = useState(true)
  const [macdOn, setMacd] = useState(true)

  const assets = useAssets()
  const asset = assets.data?.find((a) => a.symbol === sym)
  const lastDate = asset?.last_date ?? undefined
  const years = RANGES.find((r) => r.label === range)?.years ?? 1
  const start = lastDate && years ? yearsBefore(lastDate, years) : undefined
  const ohlcv = useOhlcv(sym, start)
  const ind = useIndicators(sym, start)
  const quality = useDataQuality(sym)
  const risk = useRisk(sym)
  const prediction = usePrediction(sym)
  const anomalies = useAnomalies(sym, start)
  const [showAlerts, setShowAlerts] = useState(true)
  const alerts = useMemo(() => anomalies.data?.alerts ?? [], [anomalies.data])
  const markers = useMemo<Marker[]>(
    () => (showAlerts ? alerts.map((a) => ({ date: a.detection_date, label: `SAS ${a.score.toFixed(0)}`, severe: a.category === 'CRITICAL' || a.category === 'HIGH' })) : []),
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
    <section className="space-y-4 p-5">
      <PageHeader
        title={`${sym}${asset?.name ? ` · ${asset.name}` : ''}`}
        nature="historical"
        subtitle={asset ? `${asset.asset_type.toUpperCase()} · ${asset.bars.toLocaleString()} daily bars · ${asset.first_date} → ${asset.last_date}` : undefined}
      >
        <label className="sr-only" htmlFor="asset-select">Asset</label>
        <select
          id="asset-select"
          value={sym}
          onChange={(e) => navigate(assetPath(e.target.value))}
        >
          {(assets.data ?? [{ symbol: sym }]).map((a) => (
            <option key={a.symbol} value={a.symbol}>{a.symbol}</option>
          ))}
        </select>
        <div role="group" aria-label="Date range" className="flex gap-1">
          {RANGES.map((r) => (
            <Toggle key={r.label} on={range === r.label} onClick={() => setRange(r.label)}>{r.label}</Toggle>
          ))}
        </div>
      </PageHeader>

      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_300px]">
        <Card
          title="Price, volume and indicators"
          nature="historical"
          description={last ? <>Daily bars · last bar <span className="num">{last.date}</span> · gaps are shown as gaps, not filled{showAlerts && alerts.length > 0 && ' · arrows mark anomaly alerts'}</> : 'Daily bars'}
          actions={
            <div role="group" aria-label="Indicators" className="flex flex-wrap gap-1">
              <Toggle on={overlays.includes('sma')} onClick={() => flip('sma')}>SMA 20/50</Toggle>
              <Toggle on={overlays.includes('ema')} onClick={() => flip('ema')}>EMA 12/26</Toggle>
              <Toggle on={overlays.includes('bb')} onClick={() => flip('bb')}>Bollinger</Toggle>
              <Toggle on={rsiOn} onClick={() => setRsi(!rsiOn)}>RSI</Toggle>
              <Toggle on={macdOn} onClick={() => setMacd(!macdOn)}>MACD</Toggle>
              <Toggle on={showAlerts} onClick={() => setShowAlerts(!showAlerts)}>Alerts</Toggle>
            </div>
          }
        >
          {ohlcv.isError ? <ErrorState error={ohlcv.error} />
            : ind.isError ? <ErrorState error={ind.error} />
            : !bars || !ind.data ? <Skeleton className="h-[420px]" />
            : bars.length === 0 ? <Empty>No bars in this range.</Empty>
            : <PriceChart bars={bars} dates={dates} series={series} overlays={overlays} panes={panes} markers={markers} />}
        </Card>

        <div className="space-y-4">
          <Card
            title="Model estimate"
            nature="model_estimate"
            actions={<Link to={`${APP}/predictions/${sym}`} className="text-xs text-accent hover:underline">Details</Link>}
          >
            {prediction.isError ? <ErrorState error={prediction.error} />
              : !prediction.data ? <Skeleton className="h-16" />
              : (
                <div className="space-y-2">
                  <ProbabilityBar p={prediction.data.probabilities} />
                  <div className="flex flex-wrap gap-1.5">
                    {prediction.data.status === 'ABSTAIN' && <StatusBadge status="ABSTAINED" title={prediction.data.abstain_reasons.join(', ')} />}
                    <ReliabilityBadge reliable={prediction.data.is_model_reliable} />
                  </div>
                  <p className="text-[11px] text-text-faint">Next {prediction.data.horizon} trading days, as of <span className="num">{prediction.data.as_of}</span></p>
                </div>
              )}
          </Card>
          <Card
            title="Anomaly alerts"
            description="MODERATE or higher, in the chart's range"
            nature="model_estimate"
            actions={<Link to={`${APP}/surveillance/${sym}`} className="text-xs text-accent hover:underline">Investigate</Link>}
          >
            {anomalies.isError ? <ErrorState error={anomalies.error} />
              : !anomalies.data ? <Skeleton className="h-16" />
              : alerts.length === 0 ? <p className="text-xs text-text-faint">No MODERATE-or-higher alerts in this range.</p>
              : (
                <ul className="space-y-1.5">
                  {[...alerts].sort((a, b) => b.detection_date.localeCompare(a.detection_date)).slice(0, 5).map((a) => (
                    <li key={a.detection_date} className="flex items-center justify-between text-xs">
                      <span className="num text-text-muted">{a.detection_date}</span>
                      <span className="flex items-center gap-2"><span className="num">{a.score.toFixed(0)}</span><CategoryBadge category={a.category} /></span>
                    </li>
                  ))}
                </ul>
              )}
          </Card>
          <Card title="Latest" nature="historical">
            <dl className="grid grid-cols-2 gap-3">
              <Stat label="Close" value={price(last?.close)} />
              <Stat label="Change (1d)" value={pct(change, 2, true)} className={signClass(change)} />
              <Stat label="RSI 14" value={num(rsiNow, 1)} />
              <Stat label="ATR 14" value={price(risk.data?.atr)} />
              <Stat label="Volatility 20d" value={pct(risk.data?.hv_20)} />
              <Stat label="Volatility 60d" value={pct(risk.data?.hv_60)} />
              <Stat label="Max drawdown" value={pct(risk.data?.max_drawdown_hist)} className="text-negative" />
              <Stat label="As of" value={last?.date ?? '–'} />
            </dl>
          </Card>
          <Card title="Data quality" nature="historical">
            {quality.isError ? <ErrorState error={quality.error} />
              : !quality.data ? <Skeleton className="h-24" />
              : (
                <dl className="grid grid-cols-2 gap-3">
                  <Stat label="Rows stored" value={quality.data.rows_stored.toLocaleString()} />
                  <Stat label="Rejected" value={quality.data.rejected.toLocaleString()} />
                  <Stat label="Duplicates" value={quality.data.duplicates.toLocaleString()} />
                  <Stat label="Gaps" value={quality.data.gaps.toLocaleString()} />
                  <Stat label="Last ingest" value={quality.data.run_at.slice(0, 10)} />
                  <Stat label="Snapshot" value={quality.data.snapshot_sha256?.slice(0, 8) ?? '–'} />
                </dl>
              )}
          </Card>
        </div>
      </div>
    </section>
  )
}
