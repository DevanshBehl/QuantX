import type { ReactNode } from 'react'

import type { DataNature } from '../../theme/tokens'
import { DataNatureBadge } from './DataNatureBadge'

export function Card({ title, nature, actions, children, className = '' }: {
  title?: string
  nature?: DataNature
  actions?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section className={`rounded-lg border border-border bg-surface ${className}`}>
      {(title || actions) && (
        <header className="flex items-center justify-between gap-2 border-b border-border px-4 py-2.5">
          <div className="flex items-center gap-2">
            {title && <h2 className="text-sm font-semibold">{title}</h2>}
            {nature && <DataNatureBadge nature={nature} />}
          </div>
          {actions}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  )
}
