import { tint } from '../theme/tokens'

/**
 * A chart legend in HTML, so every line, area, band and marker on a chart is named, in the same
 * style for Recharts and Lightweight Charts alike.
 */
export type LegendKind = 'line' | 'dashed' | 'area' | 'bar' | 'band' | 'marker-up' | 'marker-down' | 'dot'

export interface LegendItem {
  label: string
  color: string
  kind?: LegendKind
  hint?: string // explained on hover
}

function Swatch({ color, kind = 'line' }: { color: string; kind?: LegendKind }) {
  switch (kind) {
    case 'dashed':
      return <span className="w-4 border-t-2 border-dashed" style={{ borderColor: color }} />
    case 'area':
      return <span className="h-2.5 w-4 rounded-sm border" style={{ background: tint(color, 20), borderColor: color }} />
    case 'bar':
      return <span className="h-2.5 w-2.5 rounded-[2px]" style={{ background: color }} />
    case 'band':
      return <span className="h-2.5 w-4 rounded-[2px]" style={{ background: tint(color, 15), boxShadow: `inset 0 1px 0 ${color}` }} />
    case 'marker-up':
      return <span className="text-[10px] leading-none" style={{ color }}>▲</span>
    case 'marker-down':
      return <span className="text-[10px] leading-none" style={{ color }}>▼</span>
    case 'dot':
      return <span className="size-2 rounded-full" style={{ background: color }} />
    default:
      return <span className="h-0.5 w-4 rounded-full" style={{ background: color }} />
  }
}

export function Legend({ items, className = '' }: { items: LegendItem[]; className?: string }) {
  return (
    <ul aria-label="Legend" className={`flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[11px] text-text-muted ${className}`}>
      {items.map((i) => (
        <li key={i.label} className="inline-flex items-center gap-1.5" title={i.hint}>
          <span aria-hidden="true" className="inline-flex w-4 items-center justify-center">
            <Swatch color={i.color} kind={i.kind} />
          </span>
          {i.label}
        </li>
      ))}
    </ul>
  )
}
