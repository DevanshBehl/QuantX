import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { colors } from '../theme/tokens'
import { axis, grid, legend, tooltip } from './theme'

export interface Curve { prob_pred: number[]; prob_true: number[] }

const toPoints = (c: Curve | undefined) =>
  (c?.prob_pred ?? []).map((x, i) => ({ x: x * 100, y: (c!.prob_true[i] ?? NaN) * 100 }))

/**
 * Observed frequency against forecast probability for one class, before and after calibration.
 * A perfectly calibrated forecast lies on the diagonal.
 */
export function ReliabilityDiagram({ label, before, after, height = 210 }: {
  label: string
  before?: Curve
  after?: Curve
  height?: number
}) {
  const b = toPoints(before)
  const a = toPoints(after)
  const xs = [...b, ...a].map((p) => p.x)
  const hi = Math.min(100, Math.ceil((Math.max(60, ...xs, ...[...b, ...a].map((p) => p.y)) + 5) / 10) * 10)
  const diag = [{ x: 0, y: 0 }, { x: hi, y: hi }]
  return (
    <figure>
      <figcaption className="mb-1 text-xs font-medium text-text-muted">{label}</figcaption>
      <div style={{ height }} aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart margin={{ top: 4, right: 8, bottom: 14, left: -10 }}>
            <CartesianGrid {...grid} />
            <XAxis type="number" dataKey="x" domain={[0, hi]} {...axis} unit="%" label={{ value: 'Forecast probability', position: 'insideBottom', offset: -8, fill: colors.textFaint, fontSize: 10 }} />
            <YAxis type="number" dataKey="y" domain={[0, hi]} {...axis} unit="%" width={48} />
            <Tooltip {...tooltip} formatter={(v) => `${Number(v).toFixed(1)}%`} labelFormatter={(v) => `Forecast ${Number(v).toFixed(1)}%`} />
            <Legend {...legend} verticalAlign="top" height={20} />
            <Line data={diag} dataKey="y" name="Perfect calibration" stroke={colors.borderStrong} strokeDasharray="4 4" dot={false} isAnimationActive={false} />
            <Line data={b} dataKey="y" name="Raw" stroke={colors.neutral} strokeWidth={1.2} dot={{ r: 2 }} isAnimationActive={false} />
            <Line data={a} dataKey="y" name="Calibrated" stroke={colors.info} strokeWidth={1.6} dot={{ r: 2.5 }} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <p className="sr-only">
        {label}: calibrated forecasts {a.map((p) => `${p.x.toFixed(0)}% → observed ${p.y.toFixed(0)}%`).join(', ')}.
      </p>
    </figure>
  )
}
