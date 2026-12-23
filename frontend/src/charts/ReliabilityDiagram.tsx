import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { colors } from '../theme/tokens'
import { animate, axis, axisTitle, grid, tooltip } from './theme'

export interface Curve { prob_pred: number[]; prob_true: number[] }

const toPoints = (c: Curve | undefined) =>
  (c?.prob_pred ?? []).map((x, i) => ({ x: x * 100, y: (c!.prob_true[i] ?? NaN) * 100 }))

/**
 * Observed frequency against forecast probability for one class, before and after calibration.
 * A perfectly calibrated forecast lies on the diagonal.
 */
export function ReliabilityDiagram({ label, before, after, height = 220 }: {
  label: string
  before?: Curve
  after?: Curve
  height?: number
}) {
  const b = toPoints(before)
  const a = toPoints(after)
  const hi = Math.min(100, Math.ceil((Math.max(60, ...[...b, ...a].flatMap((p) => [p.x, p.y])) + 5) / 10) * 10)
  const diag = [{ x: 0, y: 0 }, { x: hi, y: hi }]
  return (
    <figure>
      <figcaption className="mb-1 text-xs font-medium text-text">{label}</figcaption>
      <div style={{ height }} aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart margin={{ top: 4, right: 8, bottom: 16, left: 8 }}>
            <CartesianGrid {...grid} />
            <XAxis type="number" dataKey="x" domain={[0, hi]} {...axis} unit="%" label={axisTitle('Forecast probability')} />
            <YAxis type="number" dataKey="y" domain={[0, hi]} {...axis} unit="%" width={52} label={axisTitle('Observed frequency', 'insideLeft')} />
            <Tooltip {...tooltip} formatter={(v, name) => [`${Number(v).toFixed(1)}%`, String(name)]} labelFormatter={(v) => `Forecast ${Number(v).toFixed(1)}%`} />
            <Line data={diag} dataKey="y" name="Perfect calibration" stroke={colors.borderStrong} strokeDasharray="4 4" dot={false} isAnimationActive={false} />
            <Line data={b} dataKey="y" name="Before calibration" stroke={colors.neutral} strokeWidth={1.2} dot={{ r: 2 }} {...animate} />
            <Line data={a} dataKey="y" name="After calibration" stroke={colors.info} strokeWidth={1.8} dot={{ r: 2.5 }} {...animate} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <p className="sr-only">
        {label}: calibrated forecasts {a.map((p) => `${p.x.toFixed(0)}% → observed ${p.y.toFixed(0)}%`).join(', ')}.
      </p>
    </figure>
  )
}
