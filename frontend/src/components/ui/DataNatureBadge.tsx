import type { DataNature } from '../../theme/tokens'

/**
 * Every analytics panel states what kind of numbers it shows (plan.md §19.2).
 * Meaning is carried by text and icon, not color alone (accessibility requirement).
 */
const STYLES: Record<DataNature, { label: string; icon: string; className: string }> = {
  historical: { label: 'HISTORICAL', icon: '', className: 'border-neutral text-text-muted' },
  model_estimate: { label: 'MODEL ESTIMATE', icon: '~', className: 'border-positive text-positive' },
  simulated: { label: 'SIMULATED', icon: '⚗', className: 'border-warning text-warning' },
}

export function DataNatureBadge({ nature }: { nature: DataNature }) {
  const s = STYLES[nature]
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded border px-1.5 py-0.5 text-[10px] font-semibold tracking-wider ${s.className}`}
    >
      {s.icon && <span aria-hidden="true">{s.icon}</span>}
      {s.label}
    </span>
  )
}
