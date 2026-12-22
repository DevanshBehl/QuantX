import { pct } from '../../lib/format'

export interface Probs { up: number; down: number; sideways: number }

const PARTS = [
  { key: 'up', label: 'UP', bar: 'bg-positive' },
  { key: 'sideways', label: 'SIDE', bar: 'bg-neutral' },
  { key: 'down', label: 'DOWN', bar: 'bg-negative' },
] as const

/** The probability vector as one stacked bar, always with readable numbers (design.md §6.2). */
export function ProbabilityBar({ p, compact = false }: { p: Probs | null | undefined; compact?: boolean }) {
  if (!p) return <span className="text-xs text-text-faint">No estimate</span>
  const text = `P(UP) ${pct(p.up)}, P(SIDEWAYS) ${pct(p.sideways)}, P(DOWN) ${pct(p.down)}`
  return (
    <div className={compact ? 'w-40' : 'w-full'} aria-label={text} role="img">
      <div className={`flex overflow-hidden rounded-sm ${compact ? 'h-1.5' : 'h-2.5'}`}>
        {PARTS.map((x) => <div key={x.key} className={x.bar} style={{ width: `${p[x.key] * 100}%` }} />)}
      </div>
      <div className={`num mt-1 flex justify-between text-text-muted ${compact ? 'text-[10px]' : 'text-xs'}`} aria-hidden="true">
        {PARTS.map((x) => <span key={x.key}>{x.label} {pct(p[x.key], compact ? 0 : 1)}</span>)}
      </div>
    </div>
  )
}
