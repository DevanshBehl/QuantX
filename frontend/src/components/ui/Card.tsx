import type { ReactNode } from 'react'

import type { DataNature } from '../../theme/tokens'
import { DataNatureBadge } from './DataNatureBadge'
import { InfoTip } from './InfoTip'

/**
 * A panel: title, optional explanation (i), one-line context, data-nature badge and controls.
 * One padding scale everywhere: header px-5 py-3.5, body p-5 (design.md §3, §8).
 */
export function Card({ title, info, description, nature, actions, children, className = '', flush = false }: {
  title?: string
  info?: string
  description?: ReactNode
  nature?: DataNature
  actions?: ReactNode
  children: ReactNode
  className?: string
  flush?: boolean
}) {
  return (
    <section
      className={`min-w-0 rounded-lg border border-border bg-surface transition-[border-color,box-shadow] duration-200 hover:border-border-strong/80 hover:shadow-[0_8px_24px_-16px_rgb(0_0_0/0.8)] ${className}`}
      aria-label={title}
    >
      {(title || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2 border-b border-border px-5 py-3.5">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              {title && <h2 className="text-sm font-semibold tracking-tight">{title}</h2>}
              {info && <InfoTip text={info} label={`About ${title}`} />}
              {nature && <DataNatureBadge nature={nature} />}
            </div>
            {description && <p className="mt-1 text-xs leading-relaxed text-text-faint">{description}</p>}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={flush ? '' : 'p-5'}>{children}</div>
    </section>
  )
}
