import type { DataNature } from '../../theme/tokens'

/**
 * Every analytics panel states what kind of numbers it shows (plan.md §19.2). It is a quiet label,
 * because it is on every panel; its shape differs as well as its colour (accessibility).
 */
const STYLES: Record<DataNature, { label: string; mark: string }> = {
  historical: { label: 'HISTORICAL', mark: 'bg-neutral' },
  model_estimate: { label: 'MODEL ESTIMATE', mark: 'rotate-45 bg-info' },
  simulated: { label: 'SIMULATED', mark: 'rounded-full border-[1.5px] border-warning-mark' },
}

export function DataNatureBadge({ nature }: { nature: DataNature }) {
  const s = STYLES[nature]
  return (
    <span className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap text-[10px] font-medium tracking-[0.04em] text-text-faint">
      <span aria-hidden="true" className={`size-[7px] ${s.mark}`} />
      <span>{s.label}</span>
    </span>
  )
}
