import { Area, AreaChart, CartesianGrid, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { colors } from '../theme/tokens'
import { axis, grid, tooltip } from './theme'

export interface SasPoint { date: string; score: number }

/**
 * Daily Suspicious Activity Score (0–100) with the category cut-offs. Days without a score are
 * gaps, not zeros. `highlight` marks a detection date.
 */
export function SasTimeline({ points, cuts, highlight, height = 200 }: {
  points: SasPoint[]
  cuts: number[]
  highlight?: string
  height?: number
}) {
  const peak = points.reduce<SasPoint | null>((m, p) => (!m || p.score > m.score ? p : m), null)
  const summary = peak
    ? `SAS from ${points[0]!.date} to ${points.at(-1)!.date}; highest ${peak.score.toFixed(0)} on ${peak.date}.`
    : 'No scores in this range.'
  return (
    <figure>
      <div style={{ height }} aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={points} margin={{ top: 6, right: 8, bottom: 0, left: -12 }}>
            <CartesianGrid {...grid} vertical={false} />
            <XAxis dataKey="date" {...axis} minTickGap={48} />
            <YAxis domain={[0, 100]} ticks={[0, ...cuts, 100]} {...axis} width={44} unit="" />
            <Tooltip {...tooltip} formatter={(v) => [Number(v).toFixed(1), 'SAS (0–100)']} />
            {cuts.map((c, i) => (
              <ReferenceArea key={c} y1={c} y2={cuts[i + 1] ?? 100} fill={[colors.warning, colors.high, colors.negative][i]} fillOpacity={0.07} ifOverflow="hidden" />
            ))}
            {cuts.map((c, i) => (
              <ReferenceLine key={`l${c}`} y={c} stroke={[colors.warning, colors.high, colors.negative][i]} strokeDasharray="3 3" strokeOpacity={0.6} />
            ))}
            {highlight && <ReferenceLine x={highlight} stroke={colors.info} strokeOpacity={0.8} />}
            <Area type="linear" dataKey="score" stroke={colors.textMuted} strokeWidth={1.2} fill={colors.textMuted} fillOpacity={0.08} isAnimationActive={false} connectNulls={false} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="mt-1 text-xs text-text-faint">
        {summary} Shaded bands: MODERATE from {cuts[0]}, HIGH from {cuts[1]}, CRITICAL from {cuts[2]}.
        {highlight && ' Blue line: detection date.'}
      </figcaption>
    </figure>
  )
}
