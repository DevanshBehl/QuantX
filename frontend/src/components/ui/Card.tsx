import type { ReactNode } from 'react'

import type { DataNature } from '../../theme/tokens'
import { DataNatureBadge } from './DataNatureBadge'

/** A panel: title, optional context line, data-nature badge and controls (design.md §8). */
export function Card({ title, description, nature, actions, children, className = '', flush = false }: {
  title?: string
  description?: ReactNode
  nature?: DataNature
  actions?: ReactNode
  children: ReactNode
  className?: string
  flush?: boolean
}) {
  return (
    <section className={`min-w-0 rounded-lg border border-border bg-surface ${className}`} aria-label={title}>
      {(title || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-2 border-b border-border px-4 py-2.5">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              {title && <h2 className="text-[13px] font-semibold">{title}</h2>}
              {nature && <DataNatureBadge nature={nature} />}
            </div>
            {description && <p className="mt-0.5 text-xs text-text-faint">{description}</p>}
          </div>
          {actions}
        </header>
      )}
      <div className={flush ? '' : 'p-4'}>{children}</div>
    </section>
  )
}
