/** A small set of 16px line icons (stroke = currentColor), so no icon library is needed. */
const PATHS = {
  overview: 'M2.5 2.5h4.5v4.5H2.5zM9 2.5h4.5v4.5H9zM2.5 9h4.5v4.5H2.5zM9 9h4.5v4.5H9z',
  scanner: 'M2 3.5h12M2 6.5h12M2 9.5h12M2 12.5h12M5.5 2v12',
  indices: 'M8 14.5a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zM1.5 8h13M8 1.5c-4.3 4-4.3 9 0 13M8 1.5c4.3 4 4.3 9 0 13',
  asset: 'M4 2v12M3 5h2v5H3zM8 3v10M7 6h2v4H7zM12 4v9M11 7h2v3h-2z',
  surveillance: 'M8 1.8l5.2 2v4c0 3-2.2 5.2-5.2 6.4C5 13 2.8 10.8 2.8 7.8v-4zM8 5.5v3M8 10.5v.5',
  predictions: 'M1.5 13.5h13M2.5 13c2-.4 2.6-8.5 5.5-8.5s3.5 8.1 5.5 8.5',
  decisions: 'M3 2.5v4.5c0 1.5 1 2.5 2.5 2.5H13M10.5 7l2.5 2.5-2.5 2.5M3 7v6.5',
  risk: 'M2 12a6 6 0 0 1 12 0M8 12l2.8-3.8M4.5 12h.01M11.5 12h.01',
  backtesting: 'M1.5 13.5h13M2.5 11l3-3.5 3 2 5-6M11 3.5h2.5V6',
  search: 'M7 12A5 5 0 1 0 7 2a5 5 0 0 0 0 10zM14 14l-3.5-3.5',
  collapse: 'M10 3.5 5.5 8l4.5 4.5',
  expand: 'M6 3.5 10.5 8 6 12.5',
  alert: 'M8 2 1.5 13.5h13zM8 6.5v3.2M8 11.6v.4',
  check: 'M3 8.5l3.2 3L13 4.5',
  cross: 'M4 4l8 8M12 4l-8 8',
  info: 'M8 14.5a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zM8 7.2v4M8 4.8v.4',
  pause: 'M8 14.5a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zM6.3 5.8v4.4M9.7 5.8v4.4',
  clock: 'M8 14.5a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zM8 4.5V8l2.5 1.5',
  sun: 'M8 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM8 1.5v1.2M8 13.3v1.2M1.5 8h1.2M13.3 8h1.2M3.4 3.4l.9.9M11.7 11.7l.9.9M3.4 12.6l.9-.9M11.7 4.3l.9-.9',
  moon: 'M13.5 9.6A5.8 5.8 0 0 1 6.4 2.5a5.8 5.8 0 1 0 7.1 7.1z',
  reset: 'M2.5 8a5.5 5.5 0 1 0 1.8-4.1M2.5 2.5v3h3',
} as const

export type IconName = keyof typeof PATHS

/** 16px by default; a `size-*` class in `className` overrides it, other classes add to it. */
export function Icon({ name, className = '', label }: { name: IconName; className?: string; label?: string }) {
  const size = /(^|\s)size-/.test(className) ? '' : 'size-4 '
  return (
    <svg
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.4}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`shrink-0 ${size}${className}`}
      role={label ? 'img' : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
    >
      <path d={PATHS[name]} />
    </svg>
  )
}
