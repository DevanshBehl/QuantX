import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { colors } from '../theme/tokens'
import { Legend } from './Legend'
import { animate, axis, axisTitle, grid, tooltip } from './theme'

export interface CoveragePoint { threshold: number; coverage: number; accuracy?: number | null }

/**
 * What abstaining buys: as the confidence threshold rises, fewer rows get a prediction
 * (coverage) and, if abstention helps, accuracy on the rest rises. Accuracy is missing (a gap)
 * once no rows remain.
 */
export function CoverageChart({ points, height = 220 }: { points: CoveragePoint[]; height?: number }) {
  const data = points.map((p) => ({
    t: Math.round(p.threshold * 100),
    coverage: p.coverage * 100,
    accuracy: p.accuracy === null || p.accuracy === undefined ? null : p.accuracy * 100,
  }))
  return (
    <div className="space-y-2">
      <Legend items={[
        { label: 'Share of forecasts kept (coverage)', color: colors.neutral },
        { label: 'Accuracy of the kept forecasts', color: colors.info },
      ]} />
      <div style={{ height }} aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 4, right: 8, bottom: 16, left: 8 }}>
            <CartesianGrid {...grid} />
            <XAxis dataKey="t" type="number" domain={['dataMin', 'dataMax']} {...axis} unit="%" label={axisTitle('Minimum highest probability to keep a forecast')} />
            <YAxis domain={[0, 100]} {...axis} unit="%" width={52} label={axisTitle('Percent', 'insideLeft')} />
            <Tooltip {...tooltip} formatter={(v, name) => [v === null ? 'no rows' : `${Number(v).toFixed(1)}%`, String(name)]} labelFormatter={(v) => `Keep if highest probability ≥ ${v}%`} />
            <Line dataKey="coverage" name="Coverage" stroke={colors.neutral} dot={false} strokeWidth={1.5} {...animate} />
            <Line dataKey="accuracy" name="Accuracy of kept" stroke={colors.info} dot={false} strokeWidth={1.8} connectNulls={false} {...animate} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}
