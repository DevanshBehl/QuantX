import { Area, AreaChart, CartesianGrid, Legend, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { colors } from '../theme/tokens'
import { axis, grid, legend, tooltip } from './theme'

export interface HistoryRow { date: string; up: number; sideways: number; down: number; fold: number }

/**
 * Walk-forward probabilities over time as a stacked area (they sum to 100%). Vertical lines mark
 * where a new yearly model takes over.
 */
export function ProbabilityHistory({ rows, height = 230 }: { rows: HistoryRow[]; height?: number }) {
  const data = rows.map((r) => ({ ...r, up: r.up * 100, sideways: r.sideways * 100, down: r.down * 100 }))
  const refits = rows.filter((r, i) => i > 0 && r.fold !== rows[i - 1]!.fold).map((r) => r.date)
  return (
    <div style={{ height }} aria-hidden="true">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} stackOffset="expand" margin={{ top: 4, right: 8, bottom: 0, left: -12 }}>
          <CartesianGrid {...grid} vertical={false} />
          <XAxis dataKey="date" {...axis} minTickGap={56} />
          <YAxis {...axis} width={44} tickFormatter={(v: number) => `${Math.round(v * 100)}%`} />
          <Tooltip {...tooltip} formatter={(v, name) => [`${Number(v).toFixed(1)}%`, String(name)]} />
          <Legend {...legend} verticalAlign="top" height={20} />
          {refits.map((d) => <ReferenceLine key={d} x={d} stroke={colors.borderStrong} strokeDasharray="3 3" />)}
          <Area type="step" dataKey="up" name="P(UP)" stackId="p" stroke="none" fill={colors.positive} fillOpacity={0.55} isAnimationActive={false} />
          <Area type="step" dataKey="sideways" name="P(SIDEWAYS)" stackId="p" stroke="none" fill={colors.neutral} fillOpacity={0.35} isAnimationActive={false} />
          <Area type="step" dataKey="down" name="P(DOWN)" stackId="p" stroke="none" fill={colors.negative} fillOpacity={0.55} isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}
