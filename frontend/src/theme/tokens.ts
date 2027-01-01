/**
 * Design tokens as CSS variables. Every value lives once, in src/index.css; this file only names
 * them for the chart code. The meaning colours here (positive, warning, …) are the graph colours:
 * the interface itself is black and white. SVG charts (Recharts) use the variables directly; a
 * canvas chart (Lightweight Charts) needs real values, so it calls `resolve`.
 */
export const colors = {
  bg: 'var(--color-bg)',
  surface: 'var(--color-surface)',
  surface2: 'var(--color-surface-2)',
  border: 'var(--color-border)',
  borderStrong: 'var(--color-border-strong)',
  text: 'var(--color-text)',
  textMuted: 'var(--color-text-muted)',
  textFaint: 'var(--color-text-faint)',
  accent: 'var(--color-graph-1)',
  positive: 'var(--color-graph-up)',
  negative: 'var(--color-graph-down)',
  warning: 'var(--color-graph-warning)',
  high: 'var(--color-graph-high)',
  info: 'var(--color-graph-1)',
  neutral: 'var(--color-graph-neutral)',
} as const

export const fonts = { sans: "'IBM Plex Sans Variable', ui-sans-serif, system-ui, sans-serif" } as const

export type DataNature = 'historical' | 'model_estimate' | 'simulated'

const slot = (n: number) => `var(--color-graph-${n})`

/**
 * One colour per meaning, used by every chart and its legend (so "Up", "Strategy" or "SMA 20" is
 * the same colour everywhere). Green and red only ever mean up and down.
 */
export const series = {
  up: colors.positive,
  down: colors.negative,
  sideways: colors.neutral,
  strategy: slot(1),
  benchmark: colors.neutral,
  sma20: slot(1),
  sma50: slot(2),
  ema12: slot(5),
  ema26: slot(7),
  bollinger: colors.neutral,
  rsi: slot(7),
  macd: slot(1),
  macdSignal: slot(2),
  vol20: slot(2),
  vol60: slot(1),
  atr: slot(1),
  drawdown: colors.negative,
  anomaly: colors.warning,
} as const

/** Distinct line colours for the index comparison, in the order the indices are listed. */
export const indexPalette = [slot(1), slot(4), slot(5), slot(2), slot(3), slot(7), slot(6), slot(8)] as const

/** The #rrggbb value of a token, with an optional two-digit alpha. */
export function resolve(token: string, alpha = ''): string {
  const name = /^var\((.+)\)$/.exec(token)?.[1]
  const raw = name ? getComputedStyle(document.documentElement).getPropertyValue(name).trim() : token
  // the CSS minifier shortens #ffffff to #fff
  const hex = /^#[0-9a-f]{3}$/i.test(raw) ? raw.replace(/[0-9a-f]/gi, '$&$&') : raw
  return /^#[0-9a-f]{6}$/i.test(hex) ? hex + alpha : '#808080' + alpha
}

/** A token mixed with transparency, for tints in HTML and SVG. */
export const tint = (token: string, percent: number) => `color-mix(in srgb, ${token} ${percent}%, transparent)`
