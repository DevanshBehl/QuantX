import type { ButtonHTMLAttributes, ReactNode } from 'react'

/**
 * The few controls every page uses, so sizes, paddings and states are identical everywhere
 * (design.md §3: small radius, compact, accent only for the primary action and the selected option).
 */

type Variant = 'primary' | 'secondary' | 'ghost'
const VARIANTS: Record<Variant, string> = {
  primary: 'bg-accent text-bg font-medium hover:bg-accent/90',
  secondary: 'border border-border-strong bg-surface text-text hover:bg-surface-2 hover:border-text-faint',
  ghost: 'text-text-muted hover:text-text hover:bg-surface-2',
}

export function Button({ variant = 'secondary', size = 'md', className = '', children, ...rest }: {
  variant?: Variant
  size?: 'sm' | 'md'
} & ButtonHTMLAttributes<HTMLButtonElement>) {
  const sz = size === 'sm' ? 'h-7 px-2.5 text-xs' : 'h-8 px-3.5 text-[13px]'
  return (
    <button
      type="button"
      {...rest}
      className={`inline-flex items-center justify-center gap-1.5 rounded-md ${sz} ${VARIANTS[variant]} disabled:pointer-events-none disabled:opacity-40 ${className}`}
    >
      {children}
    </button>
  )
}

/** A row of mutually exclusive options (ranges, scales, models). The active one is marked. */
export function Segmented<T extends string>({ label, options, value, onChange }: {
  label: string
  options: readonly { value: T; label: string; title?: string }[]
  value: T
  onChange: (v: T) => void
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-md overflow-hidden border border-border-strong bg-input">
      {options.map((o) => {
        const on = o.value === value
        return (
          <button
            key={o.value}
            type="button"
            title={o.title}
            aria-pressed={on}
            onClick={() => onChange(o.value)}
            className={`h-[30px] border-border px-3 text-xs not-first:border-l ${on ? 'bg-accent-soft font-medium text-accent' : 'text-text-muted hover:bg-surface-2 hover:text-text'}`}
          >
            {o.label}
          </button>
        )
      })}
    </div>
  )
}

/** A switch-like toggle for showing or hiding one thing (an overlay, a pane). */
export function Toggle({ on, onClick, children, swatch }: { on: boolean; onClick: () => void; children: ReactNode; swatch?: string }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={onClick}
      className={`inline-flex h-7 items-center gap-1.5 rounded-md border px-2.5 text-xs ${on ? 'border-border-strong bg-surface-2 text-text' : 'border-border text-text-muted hover:border-border-strong hover:text-text'}`}
    >
      {swatch && <span aria-hidden="true" className="h-0.5 w-3 rounded-full" style={{ background: swatch, opacity: on ? 1 : 0.4 }} />}
      {children}
    </button>
  )
}

/** A labelled form control: the label sits above, an optional hint below. */
export function Field({ label, hint, children, className = '' }: { label: string; hint?: string; children: ReactNode; className?: string }) {
  return (
    <label className={`block text-xs ${className}`}>
      <span className="mb-1 block font-medium text-text-muted">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-[11px] text-text-faint">{hint}</span>}
    </label>
  )
}

/** A compact inline label + control, for page toolbars. */
export function InlineField({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="inline-flex items-center gap-2 text-xs text-text-muted">
      <span>{label}</span>
      {children}
    </label>
  )
}
