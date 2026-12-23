import { pct } from '../../lib/format'
import { series } from '../../theme/tokens'

export interface Probs { up: number; down: number; sideways: number }

const PARTS = [
  { key: 'up', label: 'Up', color: series.up },
  { key: 'sideways', label: 'Sideways', color: series.sideways },
  { key: 'down', label: 'Down', color: series.down },
] as const

/**
 * The probability vector as one stacked bar that grows into place, always with readable labels
 * (design.md §6.2). The segments are in the same order and colours everywhere.
 */
export function ProbabilityBar({ p, compact = false }: { p: Probs | null | undefined; compact?: boolean }) {
  if (!p) return <span className="text-xs text-text-faint">No estimate</span>
  const text = `Probability up ${pct(p.up)}, sideways ${pct(p.sideways)}, down ${pct(p.down)}`
  return (
    <div className={compact ? 'w-56' : 'w-full'} aria-label={text} role="img" title={text}>
      <div className={`flex overflow-hidden rounded-full bg-surface-2 ${compact ? 'h-1.5' : 'h-2.5'}`}>
        <div className="flex w-full animate-grow-x">
          {PARTS.map((x) => <div key={x.key} style={{ width: `${p[x.key] * 100}%`, background: x.color }} />)}
        </div>
      </div>
      <div className={`mt-1.5 flex justify-between text-text-muted ${compact ? 'text-[10.5px]' : 'text-xs'}`} aria-hidden="true">
        {PARTS.map((x) => (
          <span key={x.key} className="inline-flex items-center gap-1">
            <span className="size-1.5 rounded-full" style={{ background: x.color }} />
            {x.label} <span className="num text-text">{pct(p[x.key], compact ? 0 : 1)}</span>
          </span>
        ))}
      </div>
    </div>
  )
}
