import type { ReactNode } from 'react'

import { InfoTip } from './InfoTip'

/** A label over a value; digits line up. `hint` adds an (i) that explains the figure. */
export function MetricValue({ label, value, hint, tone = '' }: { label: string; value: ReactNode; hint?: string; tone?: string }) {
  return (
    <div className="min-w-0">
      <dt className="flex items-center text-[11px] text-text-faint">
        {label}
        {hint && <InfoTip text={hint} label={`About ${label}`} />}
      </dt>
      <dd className={`num mt-0.5 truncate text-lg font-medium tracking-[-0.01em] ${tone}`}>{value}</dd>
    </div>
  )
}

const COLS = { 2: 'grid-cols-2', 3: 'grid-cols-3', 4: 'grid-cols-2 md:grid-cols-4', 6: 'grid-cols-3 lg:grid-cols-6' } as const

export function MetricGrid({ children, cols = 2 }: { children: ReactNode; cols?: keyof typeof COLS }) {
  return <dl className={`grid gap-x-5 gap-y-5 ${COLS[cols]}`}>{children}</dl>
}

export function AsOfLabel({ date, prefix = 'As of' }: { date: string | null | undefined; prefix?: string }) {
  return (
    <span className="text-xs text-text-faint">
      {prefix} <span className="num text-text-muted">{date ?? 'Not available'}</span>
    </span>
  )
}
