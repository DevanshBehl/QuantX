import {
  CandlestickSeries,
  createChart,
  createSeriesMarkers,
  HistogramSeries,
  type IChartApi,
  LineSeries,
  type Time,
} from 'lightweight-charts'
import { useEffect, useRef } from 'react'

import { colors, fonts } from '../theme/tokens'

export interface Bar { date: string; open: number; high: number; low: number; close: number; volume: number }
export type Series = Record<string, (number | null)[]>
export type Overlay = 'sma' | 'ema' | 'bb'
/** Alert arrows sit above the bar; trade entries below (up arrow) and exits above (down arrow). */
export interface Marker { date: string; label: string; severe?: boolean; kind?: 'alert' | 'entry' | 'exit' }

const OVERLAYS: Record<Overlay, { key: string; color: string; dashed?: boolean }[]> = {
  sma: [{ key: 'sma_20', color: '#60A5FA' }, { key: 'sma_50', color: '#A78BFA' }],
  ema: [{ key: 'ema_12', color: '#FBBF24' }, { key: 'ema_26', color: '#F472B6' }],
  bb: [
    { key: 'bb_upper', color: colors.neutral, dashed: true },
    { key: 'bb_mid', color: colors.neutral },
    { key: 'bb_lower', color: colors.neutral, dashed: true },
  ],
}

function line(dates: string[], values: (number | null)[] | undefined) {
  if (!values) return []
  return dates.flatMap((d, i) => {
    const v = values[i]
    return v === null || v === undefined ? [] : [{ time: d as Time, value: v }]
  })
}

/**
 * Candlesticks + volume, with optional SMA / EMA / Bollinger overlays and RSI and MACD panes
 * (TradingView Lightweight Charts v5; its attribution logo stays on, as its licence requires).
 */
export function PriceChart({ bars, dates, series, overlays, panes, markers = [], height: base = 420 }: {
  bars: Bar[]
  dates: string[]
  series: Series
  overlays: Overlay[]
  panes: { rsi: boolean; macd: boolean }
  markers?: Marker[]
  height?: number
}) {
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    const chart: IChartApi = createChart(el, {
      autoSize: true,
      layout: {
        background: { color: colors.surface },
        textColor: colors.textMuted,
        fontFamily: fonts.sans,
        attributionLogo: true,
        panes: { separatorColor: colors.border },
      },
      grid: { vertLines: { color: colors.surface2 }, horzLines: { color: colors.surface2 } },
      rightPriceScale: { borderColor: colors.border },
      timeScale: { borderColor: colors.border },
      crosshair: { mode: 0 },
    })

    const candles = chart.addSeries(CandlestickSeries, {
      upColor: colors.positive, downColor: colors.negative, borderVisible: false,
      wickUpColor: colors.positive, wickDownColor: colors.negative,
    })
    candles.setData(bars.map((b) => ({ time: b.date as Time, open: b.open, high: b.high, low: b.low, close: b.close })))
    if (markers.length) {
      const sorted = [...markers].sort((a, b) => a.date.localeCompare(b.date)) // the library needs time order
      createSeriesMarkers(candles, sorted.map((m) =>
        m.kind === 'entry'
          ? { time: m.date as Time, position: 'belowBar' as const, shape: 'arrowUp' as const, color: colors.info, text: m.label }
          : m.kind === 'exit'
            ? { time: m.date as Time, position: 'aboveBar' as const, shape: 'arrowDown' as const, color: colors.neutral, text: m.label }
            : { time: m.date as Time, position: 'aboveBar' as const, shape: 'arrowDown' as const, color: m.severe ? colors.negative : colors.warning, text: m.label },
      ))
    }
    const volume = chart.addSeries(HistogramSeries, { priceScaleId: 'volume', priceFormat: { type: 'volume' } })
    chart.priceScale('volume').applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } })
    volume.setData(bars.map((b) => ({
      time: b.date as Time, value: b.volume,
      color: b.close >= b.open ? `${colors.positive}55` : `${colors.negative}55`,
    })))

    for (const o of overlays) {
      for (const s of OVERLAYS[o]) {
        chart.addSeries(LineSeries, {
          color: s.color, lineWidth: 1, lineStyle: s.dashed ? 2 : 0,
          priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false,
        }).setData(line(dates, series[s.key]))
      }
    }

    let pane = 1
    if (panes.rsi) {
      const rsi = chart.addSeries(LineSeries, { color: colors.warning, lineWidth: 1, priceLineVisible: false }, pane)
      rsi.setData(line(dates, series.rsi_14))
      rsi.createPriceLine({ price: 70, color: colors.neutral, lineStyle: 2, lineWidth: 1, axisLabelVisible: false, title: '' })
      rsi.createPriceLine({ price: 30, color: colors.neutral, lineStyle: 2, lineWidth: 1, axisLabelVisible: false, title: '' })
      pane += 1
    }
    if (panes.macd) {
      const hist = (series.macd_hist ?? []).map((v) => (v === null ? null : v))
      chart.addSeries(HistogramSeries, { priceLineVisible: false, lastValueVisible: false }, pane).setData(
        dates.flatMap((d, i) => {
          const v = hist[i]
          return v === null || v === undefined ? [] : [{ time: d as Time, value: v, color: v >= 0 ? colors.positive : colors.negative }]
        }),
      )
      chart.addSeries(LineSeries, { color: '#60A5FA', lineWidth: 1, priceLineVisible: false }, pane).setData(line(dates, series.macd))
      chart.addSeries(LineSeries, { color: '#FBBF24', lineWidth: 1, priceLineVisible: false }, pane).setData(line(dates, series.macd_signal))
    }
    const all = chart.panes()
    all[0]?.setStretchFactor(3)
    chart.timeScale().fitContent()
    return () => chart.remove()
  }, [bars, dates, series, overlays, panes, markers])

  const height = base + (panes.rsi ? 120 : 0) + (panes.macd ? 120 : 0)
  return <div ref={ref} style={{ height }} className="w-full" data-testid="price-chart" />
}
