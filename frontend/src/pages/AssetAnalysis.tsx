import { useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'

import { PriceChart, type Overlay } from '../charts/PriceChart'
import { PageHeader } from '../components/layout/PageHeader'
import { Card } from '../components/ui/Card'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { useAssets, useDataQuality, useIndicators, useOhlcv, useRisk } from '../hooks/useApi'
import { num, pct, price, signClass, yearsBefore } from '../lib/format'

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
      className={`rounded border px-2 py-1 text-xs ${on ? 'border-positive text-positive' : 'border-border text-text-muted hover:text-text'}`}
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
    <section className="space-y-4 p-6">
      <PageHeader
        title={`${sym}${asset?.name ? ` · ${asset.name}` : ''}`}
        nature="historical"
        subtitle={asset ? `${asset.asset_type.toUpperCase()} · ${asset.bars.toLocaleString()} daily bars · ${asset.first_date} → ${asset.last_date}` : undefined}
      >
        <label className="sr-only" htmlFor="asset-select">Asset</label>
        <select
          id="asset-select"
          value={sym}
          onChange={(e) => navigate(`/asset/${e.target.value}`)}
          className="rounded border border-border bg-surface-2 px-2 py-1 text-sm"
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

      <div className="grid gap-4 xl:grid-cols-[1fr_280px]">
        <Card
          title="Price, volume and indicators"
          nature="historical"
          actions={
            <div role="group" aria-label="Indicators" className="flex flex-wrap gap-1">
              <Toggle on={overlays.includes('sma')} onClick={() => flip('sma')}>SMA 20/50</Toggle>
              <Toggle on={overlays.includes('ema')} onClick={() => flip('ema')}>EMA 12/26</Toggle>
              <Toggle on={overlays.includes('bb')} onClick={() => flip('bb')}>Bollinger</Toggle>
              <Toggle on={rsiOn} onClick={() => setRsi(!rsiOn)}>RSI</Toggle>
              <Toggle on={macdOn} onClick={() => setMacd(!macdOn)}>MACD</Toggle>
            </div>
          }
        >
          {ohlcv.isError ? <ErrorState error={ohlcv.error} />
            : ind.isError ? <ErrorState error={ind.error} />
            : !bars || !ind.data ? <Skeleton className="h-[420px]" />
            : bars.length === 0 ? <Empty>No bars in this range.</Empty>
            : <PriceChart bars={bars} dates={dates} series={series} overlays={overlays} panes={panes} />}
        </Card>

        <div className="space-y-4">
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
