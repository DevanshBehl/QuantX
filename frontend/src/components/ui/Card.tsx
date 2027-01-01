import type { ReactNode } from 'react'

import { followPointer } from '../../lib/motion'
import type { DataNature } from '../../theme/tokens'
import { DataNatureBadge } from './DataNatureBadge'
import { InfoTip } from './InfoTip'

/**
 * A panel. Its title and the kind of numbers it holds come first, then one line of context and
 * its controls. One padding scale everywhere.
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
  const head = Boolean(title || actions)
  return (
    <section onPointerMove={followPointer} className={`panel relative min-w-0 ${className}`} aria-label={title}>
      {head && (
        <header className="px-5 pb-4 pt-4">
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
            <div className="flex items-center">
              {title && <h2 className="text-[15px] font-semibold tracking-[-0.005em]">{title}</h2>}
              {info && <InfoTip text={info} label={`About ${title}`} />}
            </div>
            {nature && <DataNatureBadge nature={nature} />}
          </div>
          {(description || actions) && (
            <div className="mt-1 flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
              {description && <p className="max-w-4xl text-xs leading-relaxed text-text-faint">{description}</p>}
              {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
            </div>
          )}
        </header>
      )}
      <div className={flush ? '' : head ? 'px-5 pb-5' : 'p-5'}>{children}</div>
    </section>
  )
}
