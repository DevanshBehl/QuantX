import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { Legend } from './Legend'
import { colors } from '../theme/tokens'
import { animate, axis, axisTitle, grid, tooltip } from './theme'

export interface SeriesDef {
  key: string
  label: string
  color: string
  kind?: 'line' | 'area'
  dashed?: boolean
}

export type Row = { date: string } & Record<string, number | null | string>

/**
 * Dated series on one panel (Recharts). Every series is named in the legend; missing values are
 * gaps, never zeros. `summary` is the caption and text alternative.
 */
export function SeriesChart({ data, series, format, height = 220, domain, zero = false, log = false, yLabel, summary }: {
  data: Row[]
  series: SeriesDef[]
  format: (v: number) => string
  height?: number
  domain?: [number | 'auto' | 'dataMin' | 'dataMax', number | 'auto' | 'dataMin' | 'dataMax']
  zero?: boolean
  log?: boolean // logarithmic y axis (positive values only), for growth curves of very different size
  yLabel?: string
  summary: string
}) {
  return (
    <figure className="space-y-2">
      <Legend items={series.map((s) => ({ label: s.label, color: s.color, kind: s.kind === 'area' ? 'area' : s.dashed ? 'dashed' : 'line' }))} />
      <div style={{ height }} aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 6, right: 8, bottom: 0, left: yLabel ? 8 : 0 }}>
            <CartesianGrid {...grid} vertical={false} />
            <XAxis dataKey="date" {...axis} minTickGap={56} />
            <YAxis {...axis} width={64} tickFormatter={(v: number) => format(v)} domain={domain ?? ['auto', 'auto']}
              scale={log ? 'log' : 'auto'} allowDataOverflow={false} label={yLabel ? axisTitle(yLabel, 'insideLeft') : undefined} />
            <Tooltip {...tooltip} formatter={(v, name) => [v === null || v === undefined ? 'n/a' : format(Number(v)), String(name)]} />
            {zero && <ReferenceLine y={0} stroke={colors.borderStrong} />}
            {series.map((s) =>
              s.kind === 'area' ? (
                <Area key={s.key} dataKey={s.key} name={s.label} type="linear" stroke={s.color} strokeWidth={1.5}
                  fill={s.color} fillOpacity={0.15} connectNulls={false} dot={false} {...animate} />
              ) : (
                <Line key={s.key} dataKey={s.key} name={s.label} type="linear" stroke={s.color} strokeWidth={1.75}
                  strokeDasharray={s.dashed ? '4 3' : undefined} connectNulls={false} dot={false} activeDot={{ r: 3 }} {...animate} />
              ),
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="text-xs text-text-faint">{summary}</figcaption>
    </figure>
  )
}
