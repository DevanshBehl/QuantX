import { useEffect, useRef, useState } from 'react'

import type { ThresholdOverrides } from '../../hooks/useApi'
import { THRESHOLD_LABELS } from '../../lib/glossary'
import { Button } from './Controls'
import { Icon } from './Icon'

type Key = keyof ThresholdOverrides

const FIELDS: { key: Key; label: string; hint: string; min: number; max: number; step: number | 'any' }[] = [
  { key: 'theta_buy', label: THRESHOLD_LABELS.theta_buy, hint: 'As a fraction: 0.45 means 45%', min: 0, max: 1, step: 'any' },
  { key: 'theta_sell', label: THRESHOLD_LABELS.theta_sell, hint: 'As a fraction: 0.45 means 45%', min: 0, max: 1, step: 'any' },
  { key: 'delta', label: THRESHOLD_LABELS.delta, hint: 'How clearly the model must lean one way (0.10 = 10 points)', min: 0, max: 1, step: 'any' },
  { key: 'rho_min', label: THRESHOLD_LABELS.rho_min, hint: 'As a fraction: 0.005 means 0.5%', min: -1, max: 1, step: 'any' },
  { key: 'sas_veto', label: THRESHOLD_LABELS.sas_veto, hint: 'On the 0–100 scale', min: 0, max: 100, step: 'any' },
]

/**
 * Side drawer to re-run one decision with exploratory thresholds (plan §19.3, page 6). The frozen
 * values come from the config and are what the system uses everywhere else. It slides in over a
 * dimmed page; Escape, the close button or a click outside closes it.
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
    <>
      <div className="fixed inset-0 z-30 bg-black/70 backdrop-blur-sm animate-fade" onClick={onClose} aria-hidden="true" />
      <div role="dialog" aria-modal="false" aria-labelledby="threshold-title"
        className="fixed inset-y-0 right-0 z-40 flex w-96 max-w-full flex-col border-l border-border-strong bg-surface shadow-2xl animate-slide-left">
        <header className="flex items-center justify-between border-b border-border px-5 py-4">
          <div>
            <h2 id="threshold-title" className="text-sm font-semibold">Decision thresholds</h2>
            <p className="mt-0.5 text-xs text-text-faint">Explore how the decision would change</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close thresholds" className="rounded-md p-1 text-text-faint hover:bg-surface-2 hover:text-text">
            <Icon name="cross" />
          </button>
        </header>
        <div className="flex-1 space-y-5 overflow-auto p-5">
          <p className="rounded-lg border border-border-strong bg-surface-2 p-3 text-xs leading-relaxed text-text-muted">
            For exploration only. The frozen thresholds were chosen on validation data and drive every signal and
            backtest; changing them here only recomputes this one decision.
          </p>
          {FIELDS.map((f, i) => (
            <label key={f.key} className="block">
              <span className="flex items-baseline justify-between gap-3 text-xs">
                <span className="font-medium text-text">{f.label}</span>
                <span className="num shrink-0 text-text-faint">frozen {frozen[f.key]}</span>
              </span>
              <input
                ref={i === 0 ? first : undefined}
                type="number" inputMode="decimal" min={f.min} max={f.max} step={f.step}
                value={draft[f.key] ?? ''}
                onChange={(e) => setDraft({ ...draft, [f.key]: e.target.value })}
                aria-invalid={invalid.includes(f.key)}
                className={`num mt-1.5 h-9 w-full ${invalid.includes(f.key) ? 'border-white' : ''}`}
              />
              <span className={`mt-1 block text-[11px] ${invalid.includes(f.key) ? 'text-white' : 'text-text-faint'}`}>{f.hint}; between {f.min} and {f.max}</span>
            </label>
          ))}
        </div>
        <footer className="flex justify-between gap-2 border-t border-border px-5 py-4">
          <Button size="sm" onClick={() => setDraft(Object.fromEntries(FIELDS.map((f) => [f.key, String(frozen[f.key])])) as Record<Key, string>)}>
            Use frozen values
          </Button>
          <Button size="sm" variant="primary" onClick={apply} disabled={invalid.length > 0}>Recompute decision</Button>
        </footer>
      </div>
    </>
  )
}
