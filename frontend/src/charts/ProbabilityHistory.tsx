import { Area, AreaChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { colors, series } from '../theme/tokens'
import { Legend } from './Legend'
import { animate, axis, axisTitle, grid, tooltip } from './theme'

export interface HistoryRow { date: string; up: number; sideways: number; down: number; fold: number }

/**
 * Walk-forward probabilities over time as a stacked area (they sum to 100%). Dashed vertical lines
 * mark where a new yearly model takes over.
 */
export function ProbabilityHistory({ rows, height = 230 }: { rows: HistoryRow[]; height?: number }) {
  const data = rows.map((r) => ({ ...r, up: r.up * 100, sideways: r.sideways * 100, down: r.down * 100 }))
  const refits = rows.filter((r, i) => i > 0 && r.fold !== rows[i - 1]!.fold).map((r) => r.date)
  return (
    <div className="space-y-2">
      <Legend items={[
        { label: 'Probability of up', color: series.up, kind: 'area' },
        { label: 'Probability of sideways', color: series.sideways, kind: 'area' },
        { label: 'Probability of down', color: series.down, kind: 'area' },
        ...(refits.length ? [{ label: 'New yearly model', color: colors.borderStrong, kind: 'dashed' as const }] : []),
      ]} />
      <div style={{ height }} aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data} stackOffset="expand" margin={{ top: 4, right: 8, bottom: 0, left: 8 }}>
            <CartesianGrid {...grid} vertical={false} />
            <XAxis dataKey="date" {...axis} minTickGap={56} />
            <YAxis {...axis} width={52} tickFormatter={(v: number) => `${Math.round(v * 100)}%`} label={axisTitle('Share of probability', 'insideLeft')} />
            <Tooltip {...tooltip} formatter={(v, name) => [`${Number(v).toFixed(1)}%`, String(name)]} />
            {refits.map((d) => <ReferenceLine key={d} x={d} stroke={colors.borderStrong} strokeDasharray="3 3" />)}
            <Area type="step" dataKey="up" name="Up" stackId="p" stroke="none" fill={series.up} fillOpacity={0.55} {...animate} />
            <Area type="step" dataKey="sideways" name="Sideways" stackId="p" stroke="none" fill={series.sideways} fillOpacity={0.35} {...animate} />
            <Area type="step" dataKey="down" name="Down" stackId="p" stroke="none" fill={series.down} fillOpacity={0.55} {...animate} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}
