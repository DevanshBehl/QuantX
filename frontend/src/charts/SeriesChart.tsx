import { Area, CartesianGrid, ComposedChart, Legend, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { axis, grid, legend, tooltip } from './theme'

export interface SeriesDef {
  key: string
  label: string
  color: string
  kind?: 'line' | 'area'
  dashed?: boolean
}

export type Row = { date: string } & Record<string, number | null | string>

/**
 * Dated series on one panel (Recharts). Missing values are gaps, never zeros. `summary` is the
 * text alternative shown under the chart for screen readers and as a caption.
 */
export function SeriesChart({ data, series, format, height = 220, domain, zero = false, log = false, summary }: {
  data: Row[]
  series: SeriesDef[]
  format: (v: number) => string
  height?: number
  domain?: [number | 'auto' | 'dataMin' | 'dataMax', number | 'auto' | 'dataMin' | 'dataMax']
  zero?: boolean
  log?: boolean // logarithmic y axis (positive values only), for growth curves of very different size
  summary: string
}) {
  return (
    <figure>
      <div style={{ height }} aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid {...grid} vertical={false} />
            <XAxis dataKey="date" {...axis} minTickGap={56} />
            <YAxis {...axis} width={64} tickFormatter={(v: number) => format(v)} domain={domain ?? ['auto', 'auto']}
              scale={log ? 'log' : 'auto'} allowDataOverflow={false} />
            <Tooltip {...tooltip} formatter={(v, name) => [v === null || v === undefined ? 'n/a' : format(Number(v)), String(name)]} />
            {series.length > 1 && <Legend {...legend} verticalAlign="top" height={20} />}
            {zero && <ReferenceLine y={0} stroke="#39454B" />}
            {series.map((s) =>
              s.kind === 'area' ? (
                <Area key={s.key} dataKey={s.key} name={s.label} type="linear" stroke={s.color} strokeWidth={1.2}
                  fill={s.color} fillOpacity={0.15} isAnimationActive={false} connectNulls={false} dot={false} />
              ) : (
                <Line key={s.key} dataKey={s.key} name={s.label} type="linear" stroke={s.color} strokeWidth={1.4}
                  strokeDasharray={s.dashed ? '4 3' : undefined} isAnimationActive={false} connectNulls={false} dot={false} />
              ),
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="mt-1 text-xs text-text-faint">{summary}</figcaption>
    </figure>
  )
}
