import type { ReactNode } from 'react'

import { CATEGORY_BAR } from '../../lib/status'
import { Icon, type IconName } from './Icon'

/**
 * Status vocabulary (design.md §7). Every state is a text label first. There is no
 * colour: the more a state matters, the more strongly its badge is drawn (outline → tint → solid). `title` explains the state where the reason is not obvious.
 */
type Tone = 'quiet' | 'outline' | 'soft' | 'strong' | 'solid'

const TONES: Record<Tone, string> = {
  quiet: 'border-border text-text-faint',
  outline: 'border-white/35 text-text',
  soft: 'border-transparent bg-white/12 text-text',
  strong: 'border-transparent bg-white/30 text-white',
  solid: 'border-transparent bg-white text-black',
}

export function Badge({ tone, icon, title, children }: { tone: Tone; icon?: IconName; title?: string; children: ReactNode }) {
  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded-[5px] border px-1.5 py-0.5 text-[10.5px] font-semibold leading-[1.3] tracking-[0.02em] ${TONES[tone]}`}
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
  RELIABLE: { tone: 'outline', icon: 'check' },
  UNRELIABLE: { tone: 'soft', icon: 'alert' },
  'STALE DATA': { tone: 'soft', icon: 'clock' },
  'INSUFFICIENT HISTORY': { tone: 'quiet', icon: 'info' },
  RUNNING: { tone: 'soft', icon: 'clock' },
  QUEUED: { tone: 'quiet', icon: 'clock' },
  COMPLETED: { tone: 'outline', icon: 'check' },
  FAILED: { tone: 'solid', icon: 'cross' },
  'NO TRADE': { tone: 'quiet', icon: 'pause' },
  ABSTAINED: { tone: 'quiet', icon: 'pause' },
  'IN-SAMPLE': { tone: 'soft', icon: 'info' },
  'TEST PERIOD': { tone: 'soft', icon: 'alert' },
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
  BUY: { tone: 'solid', label: 'BUY' },
  SELL: { tone: 'strong', label: 'SELL' },
  HOLD: { tone: 'outline', label: 'HOLD' },
  NO_TRADE: { tone: 'quiet', icon: 'pause', label: 'NO TRADE' },
}

export function DecisionBadge({ decision, title }: { decision: Decision; title?: string }) {
  const d = DECISIONS[decision]
  return <Badge tone={d.tone} icon={d.icon} title={title}>{d.label}</Badge>
}

export type { Category } from '../../lib/status'
import type { Category } from '../../lib/status'

const CATEGORY_TONE: Record<Category, Tone> = {
  LOW: 'quiet', MODERATE: 'soft', HIGH: 'strong', CRITICAL: 'solid',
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
      <span className="h-1 w-14 overflow-hidden rounded-full bg-white/10" aria-hidden="true">
        <span className={`block h-full rounded-full animate-grow-x ${CATEGORY_BAR[category]}`} style={{ width: `${score}%` }} />
      </span>
      <CategoryBadge category={category} />
    </span>
  )
}
