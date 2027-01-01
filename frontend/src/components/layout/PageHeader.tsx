import type { ReactNode } from 'react'

import type { DataNature } from '../../theme/tokens'
import { DataNatureBadge } from '../ui/DataNatureBadge'

/** The title and what the page answers, then its controls in one bar of their own. */
export function PageHeader({ title, nature, subtitle, children }: {
  title: string
  nature?: DataNature
  subtitle?: ReactNode
  children?: ReactNode
}) {
  return (
    <header>
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
        <h1 className="text-[30px] font-semibold leading-tight tracking-[-0.02em]">{title}</h1>
        {nature && <DataNatureBadge nature={nature} />}
      </div>
      {subtitle && <p className="mt-2 max-w-3xl text-[14px] leading-relaxed text-text-muted">{subtitle}</p>}
      {children && <div className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-3 rounded-lg border border-border bg-surface px-4 py-3">{children}</div>}
    </header>
  )
}
