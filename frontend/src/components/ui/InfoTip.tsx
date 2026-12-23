import { useId, useState } from 'react'

import { Icon } from './Icon'

/**
 * A small (i) next to a term that opens its plain-language explanation on hover or keyboard
 * focus. The text is also given to screen readers, so the tooltip is never the only place it
 * exists (design.md §10).
 */
export function InfoTip({ text, label = 'More information' }: { text: string; label?: string }) {
  const [open, setOpen] = useState(false)
  const id = useId()
  return (
    <span className="relative inline-flex align-middle">
      <button
        type="button"
        aria-label={label}
        aria-describedby={id}
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={() => setOpen(false)}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        className="ml-1 rounded-full text-text-faint hover:text-text"
      >
        <Icon name="info" className="size-3.5" />
      </button>
      <span
        id={id}
        role="tooltip"
        className={open
          ? 'pointer-events-none absolute left-1/2 top-full z-40 mt-1.5 w-64 max-w-[calc(100vw-2rem)] -translate-x-1/2 rounded-md border border-border-strong bg-surface-2 px-3 py-2 text-left text-xs font-normal normal-case leading-relaxed tracking-normal text-text-muted shadow-xl animate-fade'
          : 'sr-only'}
      >
        {text}
      </span>
    </span>
  )
}

/** A term with its explanation: "Calibration error (ECE) (i)". */
export function Term({ children, tip }: { children: React.ReactNode; tip: string }) {
  return (
    <span className="inline-flex items-center">
      {children}
      <InfoTip text={tip} />
    </span>
  )
}
