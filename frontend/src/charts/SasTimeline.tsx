import { Area, AreaChart, CartesianGrid, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { colors } from '../theme/tokens'
import { Legend } from './Legend'
import { animate, axis, axisTitle, grid, tooltip } from './theme'

export interface SasPoint { date: string; score: number }

const BANDS = [
  { name: 'Moderate', color: colors.warning },
  { name: 'High', color: colors.high },
  { name: 'Critical', color: colors.negative },
]

/**
 * Daily anomaly score (0–100) with the category bands. Days without a score are gaps, not
 * zeros. `highlight` marks a detection date.
 */
export function SasTimeline({ points, cuts, highlight, height = 200 }: {
  points: SasPoint[]
  cuts: number[]
  highlight?: string
  height?: number
}) {
  const peak = points.reduce<SasPoint | null>((m, p) => (!m || p.score > m.score ? p : m), null)
  const summary = peak
    ? `Anomaly score from ${points[0]!.date} to ${points.at(-1)!.date}; highest ${peak.score.toFixed(0)} on ${peak.date}.`
    : 'No scores in this range.'
  return (
    <figure className="space-y-2">
      <Legend items={[
        { label: 'Daily anomaly score', color: colors.textMuted, kind: 'area' },
        ...BANDS.map((b, i) => ({ label: `${b.name} (${cuts[i]}+)`, color: b.color, kind: 'band' as const })),
        ...(highlight ? [{ label: 'Detection day', color: colors.info }] : []),
      ]} />
      <div style={{ height }} aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={points} margin={{ top: 6, right: 8, bottom: 0, left: 8 }}>
            <CartesianGrid {...grid} vertical={false} />
            <XAxis dataKey="date" {...axis} minTickGap={48} />
            <YAxis domain={[0, 100]} ticks={[0, ...cuts, 100]} {...axis} width={44} label={axisTitle('Score (0–100)', 'insideLeft')} />
            <Tooltip {...tooltip} formatter={(v) => [Number(v).toFixed(1), 'Anomaly score']} />
            {cuts.map((c, i) => (
              <ReferenceArea key={c} y1={c} y2={cuts[i + 1] ?? 100} fill={BANDS[i]!.color} fillOpacity={0.07} ifOverflow="hidden" />
            ))}
            {cuts.map((c, i) => (
              <ReferenceLine key={`l${c}`} y={c} stroke={BANDS[i]!.color} strokeDasharray="3 3" strokeOpacity={0.6} />
            ))}
            {highlight && <ReferenceLine x={highlight} stroke={colors.info} strokeOpacity={0.9} />}
            <Area type="linear" dataKey="score" name="Anomaly score" stroke={colors.textMuted} strokeWidth={1.2} fill={colors.textMuted} fillOpacity={0.08} connectNulls={false} {...animate} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="text-xs text-text-faint">{summary}</figcaption>
    </figure>
  )
}
