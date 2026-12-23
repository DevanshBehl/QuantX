import type { ReactNode } from 'react'

import { CATEGORY_BAR } from '../../lib/status'
import { Icon, type IconName } from './Icon'

/**
 * Status vocabulary (design.md §7). Every state is a text label first; colour and icon only
 * repeat it. `title` explains the state where the reason is not obvious.
 */
type Tone = 'positive' | 'negative' | 'warning' | 'high' | 'info' | 'neutral' | 'accent'

const TONES: Record<Tone, string> = {
  positive: 'border-positive/50 text-positive',
  negative: 'border-negative/50 text-negative',
  warning: 'border-warning/50 text-warning',
  high: 'border-high/50 text-high',
  info: 'border-info/50 text-info',
  neutral: 'border-border-strong text-text-muted',
  accent: 'border-accent/50 text-accent',
}

export function Badge({ tone, icon, title, children }: { tone: Tone; icon?: IconName; title?: string; children: ReactNode }) {
  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded border px-1.5 py-px text-[10.5px] font-semibold tracking-wide ${TONES[tone]}`}
    >
      {icon && <Icon name={icon} className="size-3" />}
      {children}
    </span>
  )
}

export type Status =
  | 'RELIABLE' | 'UNRELIABLE' | 'STALE DATA' | 'INSUFFICIENT HISTORY'
  | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'QUEUED' | 'NO TRADE' | 'ABSTAINED' | 'IN-SAMPLE' | 'TEST PERIOD'

const STATUS: Record<Status, { tone: Tone; icon: IconName }> = {
  RELIABLE: { tone: 'positive', icon: 'check' },
  UNRELIABLE: { tone: 'warning', icon: 'alert' },
  'STALE DATA': { tone: 'warning', icon: 'clock' },
  'INSUFFICIENT HISTORY': { tone: 'neutral', icon: 'info' },
  RUNNING: { tone: 'info', icon: 'clock' },
  QUEUED: { tone: 'neutral', icon: 'clock' },
  COMPLETED: { tone: 'positive', icon: 'check' },
  FAILED: { tone: 'negative', icon: 'cross' },
  'NO TRADE': { tone: 'neutral', icon: 'pause' },
  ABSTAINED: { tone: 'neutral', icon: 'pause' },
  'IN-SAMPLE': { tone: 'warning', icon: 'info' },
  'TEST PERIOD': { tone: 'warning', icon: 'alert' },
}

export function StatusBadge({ status, title }: { status: Status; title?: string }) {
  const s = STATUS[status]
  return <Badge tone={s.tone} icon={s.icon} title={title}>{status}</Badge>
}

export function ReliabilityBadge({ reliable }: { reliable: boolean }) {
  return reliable
    ? <StatusBadge status="RELIABLE" title="The model passed the reliability rule on its calibration holdout." />
    : <StatusBadge status="UNRELIABLE" title="The model failed the reliability rule, so every decision is NO TRADE." />
}

export type Decision = 'BUY' | 'SELL' | 'HOLD' | 'NO_TRADE'

const DECISIONS: Record<Decision, { tone: Tone; icon?: IconName; label: string }> = {
  BUY: { tone: 'positive', label: 'BUY' },
  SELL: { tone: 'negative', label: 'SELL' },
  HOLD: { tone: 'neutral', label: 'HOLD' },
  NO_TRADE: { tone: 'neutral', icon: 'pause', label: 'NO TRADE' },
}

export function DecisionBadge({ decision, title }: { decision: Decision; title?: string }) {
  const d = DECISIONS[decision]
  return <Badge tone={d.tone} icon={d.icon} title={title}>{d.label}</Badge>
}

export type { Category } from '../../lib/status'
import type { Category } from '../../lib/status'

const CATEGORY_TONE: Record<Category, Tone> = {
  LOW: 'neutral', MODERATE: 'warning', HIGH: 'high', CRITICAL: 'negative',
}

const CATEGORY_TEXT: Record<Category, string> = {
  LOW: 'Score below 40: ordinary activity', MODERATE: 'Score 40–64: somewhat unusual',
  HIGH: 'Score 65–84: highly unusual (blocks simulated trades)', CRITICAL: 'Score 85+: extremely unusual',
}

export function CategoryBadge({ category }: { category: Category }) {
  return <Badge tone={CATEGORY_TONE[category]} title={CATEGORY_TEXT[category]}>{category}</Badge>
}

/** Suspicious Activity Score with its category. Missing scores say so instead of showing 0. */
export function SASBadge({ score, category }: { score: number | null | undefined; category: Category | null | undefined }) {
  if (score === null || score === undefined || !category) {
    return <span className="text-xs text-text-faint">Not available</span>
  }
  return (
    <span className="inline-flex items-center gap-2" title={`Anomaly score ${score.toFixed(0)} of 100 (${category.toLowerCase()})`}>
      <span className="num w-7 text-right text-xs">{score.toFixed(0)}</span>
      <span className="h-1.5 w-14 overflow-hidden rounded-full bg-surface-2" aria-hidden="true">
        <span className={`block h-full animate-grow-x rounded-full ${CATEGORY_BAR[category]}`} style={{ width: `${score}%` }} />
      </span>
      <CategoryBadge category={category} />
    </span>
  )
}
