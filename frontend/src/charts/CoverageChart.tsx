import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { colors } from '../theme/tokens'
import { axis, grid, legend, tooltip } from './theme'

export interface CoveragePoint { threshold: number; coverage: number; accuracy?: number | null }

/**
 * What abstaining buys: as the confidence threshold rises, fewer rows get a prediction
 * (coverage) and, if abstention helps, accuracy on the rest rises. Accuracy is missing (a gap)
 * once no rows remain.
 */
export function CoverageChart({ points, height = 210 }: { points: CoveragePoint[]; height?: number }) {
  const data = points.map((p) => ({
    t: Math.round(p.threshold * 100),
    coverage: p.coverage * 100,
    accuracy: p.accuracy === null || p.accuracy === undefined ? null : p.accuracy * 100,
  }))
  return (
    <div style={{ height }} aria-hidden="true">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 4, right: 8, bottom: 14, left: -10 }}>
          <CartesianGrid {...grid} />
          <XAxis dataKey="t" type="number" domain={['dataMin', 'dataMax']} {...axis} unit="%" label={{ value: 'Minimum top probability', position: 'insideBottom', offset: -8, fill: colors.textFaint, fontSize: 10 }} />
          <YAxis domain={[0, 100]} {...axis} unit="%" width={48} />
          <Tooltip {...tooltip} formatter={(v) => (v === null ? 'no rows' : `${Number(v).toFixed(1)}%`)} labelFormatter={(v) => `Threshold ${v}%`} />
          <Legend {...legend} verticalAlign="top" height={20} />
          <Line dataKey="coverage" name="Coverage" stroke={colors.neutral} dot={false} strokeWidth={1.4} isAnimationActive={false} />
          <Line dataKey="accuracy" name="Accuracy on covered rows" stroke={colors.info} dot={false} strokeWidth={1.6} connectNulls={false} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
