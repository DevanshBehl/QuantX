import type { ReactNode } from 'react'

import type { DataNature } from '../../theme/tokens'
import { DataNatureBadge } from '../ui/DataNatureBadge'

export function PageHeader({ title, nature, subtitle, children }: {
  title: string
  nature?: DataNature
  subtitle?: ReactNode
  children?: ReactNode
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <div className="flex items-center gap-2.5">
          <h1 className="text-[22px] font-semibold tracking-tight">{title}</h1>
          {nature && <DataNatureBadge nature={nature} />}
        </div>
        {subtitle && <p className="mt-1 max-w-3xl text-[13px] leading-relaxed text-text-muted">{subtitle}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-3">{children}</div>}
    </div>
  )
}
