import { useEffect, useRef, useState } from 'react'

import type { ThresholdOverrides } from '../../hooks/useApi'
import { Icon } from './Icon'

type Key = keyof ThresholdOverrides

const FIELDS: { key: Key; label: string; hint: string; min: number; max: number; step: number }[] = [
  { key: 'theta_buy', label: 'θ buy', hint: 'Minimum P(UP) for a BUY', min: 0, max: 1, step: 0.01 },
  { key: 'theta_sell', label: 'θ sell', hint: 'Minimum P(DOWN) for a SELL', min: 0, max: 1, step: 0.01 },
  { key: 'delta', label: 'δ margin', hint: 'Minimum gap between P(UP) and P(DOWN)', min: 0, max: 1, step: 0.01 },
  { key: 'rho_min', label: 'ρ min', hint: 'Minimum expected net return (0.005 = 0.5%)', min: -1, max: 1, step: 0.001 },
  { key: 'sas_veto', label: 'SAS veto', hint: 'Anomaly score that blocks trading', min: 0, max: 100, step: 1 },
]

/**
 * Side drawer to re-run one decision with exploratory thresholds (plan §19.3, page 6). The frozen
 * values come from the config and are what the system uses everywhere else.
 */
export function ThresholdDrawer({ frozen, value, onApply, onClose }: {
  frozen: Record<string, number>
  value: ThresholdOverrides
  onApply: (v: ThresholdOverrides) => void
  onClose: () => void
}) {
  // mounted only while open, so the form starts from the current values each time
  const [draft, setDraft] = useState<Record<Key, string>>(
    () => Object.fromEntries(FIELDS.map((f) => [f.key, String(value[f.key] ?? frozen[f.key] ?? '')])) as Record<Key, string>,
  )
  const first = useRef<HTMLInputElement>(null)

  useEffect(() => {
    first.current?.focus()
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  const invalid = FIELDS.filter((f) => {
    const v = Number(draft[f.key])
    return draft[f.key] === '' || !Number.isFinite(v) || v < f.min || v > f.max
  }).map((f) => f.key)

  const apply = () => {
    const out: ThresholdOverrides = {}
    for (const f of FIELDS) {
      const v = Number(draft[f.key])
      if (v !== frozen[f.key]) out[f.key] = v
    }
    onApply(out)
    onClose()
  }

  return (
    <div role="dialog" aria-modal="false" aria-labelledby="threshold-title"
      className="fixed inset-y-0 right-0 z-30 flex w-80 flex-col border-l border-border-strong bg-surface shadow-2xl">
      <header className="flex items-center justify-between border-b border-border px-4 py-3">
        <h2 id="threshold-title" className="text-[13px] font-semibold">Decision thresholds</h2>
        <button type="button" onClick={onClose} aria-label="Close thresholds" className="text-text-faint hover:text-text">
          <Icon name="cross" />
        </button>
      </header>
      <div className="flex-1 space-y-4 overflow-auto p-4">
        <p className="text-xs leading-relaxed text-text-faint">
          For exploration only. The frozen thresholds were chosen on validation data and drive every signal and
          backtest; changing them here only recomputes this one decision.
        </p>
        {FIELDS.map((f, i) => (
          <label key={f.key} className="block">
            <span className="flex justify-between text-xs">
              <span className="font-medium">{f.label}</span>
              <span className="num text-text-faint">frozen {frozen[f.key]}</span>
            </span>
            <input
              ref={i === 0 ? first : undefined}
              type="number" inputMode="decimal" min={f.min} max={f.max} step={f.step}
              value={draft[f.key] ?? ''}
              onChange={(e) => setDraft({ ...draft, [f.key]: e.target.value })}
              aria-invalid={invalid.includes(f.key)}
              className={`num mt-1 w-full ${invalid.includes(f.key) ? 'border-negative' : ''}`}
            />
            <span className="mt-0.5 block text-[11px] text-text-faint">{f.hint} ({f.min} to {f.max})</span>
          </label>
        ))}
      </div>
      <footer className="flex justify-between gap-2 border-t border-border p-4">
        <button type="button" onClick={() => setDraft(Object.fromEntries(FIELDS.map((f) => [f.key, String(frozen[f.key])])) as Record<Key, string>)}
          className="rounded-[5px] border border-border px-3 py-1.5 text-xs text-text-muted hover:text-text">
          Use frozen values
        </button>
        <button type="button" onClick={apply} disabled={invalid.length > 0}
          className="rounded-[5px] bg-accent px-3 py-1.5 text-xs font-medium text-bg hover:bg-accent/90 disabled:opacity-40">
          Recompute decision
        </button>
      </footer>
    </div>
  )
}
