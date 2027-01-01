import {
  CandlestickSeries,
  createChart,
  createSeriesMarkers,
  HistogramSeries,
  type IChartApi,
  LineSeries,
  type Time,
} from 'lightweight-charts'
import { useEffect, useMemo, useRef } from 'react'

import { colors, fonts, resolve, series as palette } from '../theme/tokens'
import { useTheme } from '../lib/theme'
import { Legend, type LegendItem } from './Legend'

export interface Bar { date: string; open: number; high: number; low: number; close: number; volume: number }
export type Series = Record<string, (number | null)[]>
export type Overlay = 'sma' | 'ema' | 'bb'
/** Alert arrows sit above the bar; trade entries below (up arrow) and exits above (down arrow). */
export interface Marker { date: string; label: string; severe?: boolean; kind?: 'alert' | 'entry' | 'exit' }

const OVERLAYS: Record<Overlay, { key: string; label: string; color: string; dashed?: boolean }[]> = {
  sma: [{ key: 'sma_20', label: 'Simple moving average, 20 days', color: palette.sma20 }, { key: 'sma_50', label: 'Simple moving average, 50 days', color: palette.sma50 }],
  ema: [{ key: 'ema_12', label: 'Exponential moving average, 12 days', color: palette.ema12 }, { key: 'ema_26', label: 'Exponential moving average, 26 days', color: palette.ema26 }],
  bb: [
    { key: 'bb_upper', label: 'Bollinger Bands (20 days, ±2σ)', color: palette.bollinger, dashed: true },
    { key: 'bb_mid', label: 'Bollinger middle (20-day average)', color: palette.bollinger },
    { key: 'bb_lower', label: '', color: palette.bollinger, dashed: true },
  ],
}
const PANE = 120 // height of each indicator pane, px
const TIME_AXIS = 28

function line(dates: string[], values: (number | null)[] | undefined) {
  if (!values) return []
  return dates.flatMap((d, i) => {
    const v = values[i]
    return v === null || v === undefined ? [] : [{ time: d as Time, value: v }]
  })
}

/**
 * Candlesticks and volume with optional moving-average and Bollinger overlays, RSI and MACD panes,
 * and markers (TradingView Lightweight Charts v5; its attribution logo stays on, as its licence
 * requires). A legend names everything drawn.
 */
export function PriceChart({ bars, dates, series, overlays, panes, markers = [], alertLabel = 'Anomaly alert (score)', height: base = 420 }: {
  bars: Bar[]
  dates: string[]
  series: Series
  overlays: Overlay[]
  panes: { rsi: boolean; macd: boolean }
  markers?: Marker[]
  alertLabel?: string // what the alert arrows mean, for the legend
  height?: number
}) {
  const ref = useRef<HTMLDivElement>(null)
  const [theme] = useTheme() // a canvas cannot follow CSS variables, so it is drawn again
  const nPanes = (panes.rsi ? 1 : 0) + (panes.macd ? 1 : 0)
  const height = base + PANE * nPanes

  useEffect(() => {
    const el = ref.current
    if (!el) return
    const chart: IChartApi = createChart(el, {
      autoSize: true,
      layout: {
        background: { color: resolve(colors.surface) },
        textColor: resolve(colors.textMuted),
        fontFamily: fonts.sans,
        fontSize: 11,
        attributionLogo: true,
        panes: { separatorColor: resolve(colors.border), separatorHoverColor: resolve(colors.borderStrong) },
      },
      grid: { vertLines: { color: resolve(colors.surface2) }, horzLines: { color: resolve(colors.surface2) } },
      rightPriceScale: { borderColor: resolve(colors.border) },
      timeScale: { borderColor: resolve(colors.border) },
      crosshair: { mode: 0, vertLine: { color: resolve(colors.borderStrong), labelBackgroundColor: resolve(colors.textMuted) }, horzLine: { color: resolve(colors.borderStrong), labelBackgroundColor: resolve(colors.textMuted) } },
    })

    const [upTint, downTint] = [resolve(palette.up, '55'), resolve(palette.down, '55')]
    const [upBar, downBar] = [resolve(palette.up, 'aa'), resolve(palette.down, 'aa')]

    const candles = chart.addSeries(CandlestickSeries, {
      upColor: resolve(palette.up), downColor: resolve(palette.down), borderVisible: false,
      wickUpColor: resolve(palette.up), wickDownColor: resolve(palette.down), title: '',
    })
    candles.setData(bars.map((b) => ({ time: b.date as Time, open: b.open, high: b.high, low: b.low, close: b.close })))
    if (markers.length) {
      // many markers on a narrow chart would overlap: the legend explains them, and labels are dropped
      const crowded = markers.length > Math.max(4, Math.floor((ref.current?.clientWidth ?? 800) / 120))
      const sorted = [...markers].sort((a, b) => a.date.localeCompare(b.date)) // the library needs time order
      createSeriesMarkers(candles, sorted.map((m) =>
        m.kind === 'entry'
          ? { time: m.date as Time, position: 'belowBar' as const, shape: 'arrowUp' as const, color: resolve(palette.strategy), text: crowded ? '' : m.label }
          : m.kind === 'exit'
            ? { time: m.date as Time, position: 'aboveBar' as const, shape: 'arrowDown' as const, color: resolve(colors.neutral), text: crowded ? '' : m.label }
            : { time: m.date as Time, position: 'aboveBar' as const, shape: 'arrowDown' as const, color: m.severe ? resolve(colors.negative) : resolve(colors.warning), text: crowded ? '' : m.label },
      ))
    }
    const volume = chart.addSeries(HistogramSeries, { priceScaleId: 'volume', priceFormat: { type: 'volume' }, lastValueVisible: false, priceLineVisible: false })
    chart.priceScale('volume').applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } })
    volume.setData(bars.map((b) => ({
      time: b.date as Time, value: b.volume,
      color: b.close >= b.open ? upTint : downTint,
    })))

    for (const o of overlays) {
      for (const s of OVERLAYS[o]) {
        chart.addSeries(LineSeries, {
          color: resolve(s.color), lineWidth: 1, lineStyle: s.dashed ? 2 : 0,
          priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false,
        }).setData(line(dates, series[s.key]))
      }
    }

    let pane = 1
    if (panes.rsi) {
      const rsi = chart.addSeries(LineSeries, { color: resolve(palette.rsi), lineWidth: 1, priceLineVisible: false }, pane)
      rsi.setData(line(dates, series.rsi_14))
      rsi.createPriceLine({ price: 70, color: resolve(colors.neutral), lineStyle: 2, lineWidth: 1, axisLabelVisible: true, title: 'overbought' })
      rsi.createPriceLine({ price: 30, color: resolve(colors.neutral), lineStyle: 2, lineWidth: 1, axisLabelVisible: true, title: 'oversold' })
      pane += 1
    }
    if (panes.macd) {
      const hist = series.macd_hist ?? []
      chart.addSeries(HistogramSeries, { priceLineVisible: false, lastValueVisible: false }, pane).setData(
        dates.flatMap((d, i) => {
          const v = hist[i]
          return v === null || v === undefined ? [] : [{ time: d as Time, value: v, color: v >= 0 ? upBar : downBar }]
        }),
      )
      chart.addSeries(LineSeries, { color: resolve(palette.macd), lineWidth: 1, priceLineVisible: false }, pane).setData(line(dates, series.macd))
      chart.addSeries(LineSeries, { color: resolve(palette.macdSignal), lineWidth: 1, priceLineVisible: false }, pane).setData(line(dates, series.macd_signal))
    }
    // stretch factors share the height in proportion (setHeight on each pane in turn steals from its neighbour)
    chart.panes().forEach((p, i) => p.setStretchFactor(i === 0 ? height - TIME_AXIS - PANE * nPanes : PANE))
    chart.timeScale().fitContent()
    return () => chart.remove()
  }, [bars, dates, series, overlays, panes, markers, height, nPanes, theme])

  const legend = useMemo<LegendItem[]>(() => {
    const items: LegendItem[] = [
      { label: 'Day up (close ≥ open)', color: palette.up, kind: 'bar' },
      { label: 'Day down', color: palette.down, kind: 'bar' },
      { label: 'Volume (bottom)', color: colors.neutral, kind: 'bar' },
    ]
    for (const o of overlays) {
      for (const s of OVERLAYS[o]) if (s.label) items.push({ label: s.label, color: s.color, kind: s.dashed ? 'dashed' : 'line' })
    }
    if (markers.some((m) => (m.kind ?? 'alert') === 'alert')) items.push({ label: alertLabel, color: colors.warning, kind: 'marker-down' })
    if (markers.some((m) => m.kind === 'entry')) items.push({ label: 'Simulated buy (next open)', color: palette.strategy, kind: 'marker-up' })
    if (markers.some((m) => m.kind === 'exit')) items.push({ label: 'Simulated exit (reason)', color: colors.neutral, kind: 'marker-down' })
    return items
  }, [overlays, markers, alertLabel])

  // the indicator panes sit at fixed heights above the time axis, so their titles can be placed
  const paneTitles: { top: number; title: string; items: LegendItem[] }[] = []
  let k = 0
  if (panes.rsi) {
    paneTitles.push({ top: height - TIME_AXIS - PANE * (nPanes - k), title: 'Relative Strength Index (14 days)', items: [{ label: 'RSI', color: palette.rsi }, { label: '70 overbought / 30 oversold', color: colors.neutral, kind: 'dashed' }] })
    k += 1
  }
  if (panes.macd) {
    paneTitles.push({ top: height - TIME_AXIS - PANE * (nPanes - k), title: 'MACD (12, 26, 9)', items: [{ label: 'MACD line', color: palette.macd }, { label: 'Signal line', color: palette.macdSignal }, { label: 'Histogram', color: palette.up, kind: 'bar' }] })
  }

  return (
    <div className="space-y-3">
      <Legend items={legend} />
      <div className="relative animate-fade" style={{ height }}>
        <div ref={ref} className="absolute inset-0" data-testid="price-chart" />
        {paneTitles.map((p) => (
          <div key={p.title} className="pointer-events-none absolute left-2 z-10 flex flex-wrap items-center gap-x-3 rounded bg-surface/85 px-1.5 py-0.5" style={{ top: p.top + 4 }}>
            <span className="text-[11px] font-medium text-text">{p.title}</span>
            <Legend items={p.items} />
          </div>
        ))}
      </div>
    </div>
  )
}
