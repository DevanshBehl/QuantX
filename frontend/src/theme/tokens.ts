/**
 * Design tokens (plan.md §19.2) as JS values, for chart libraries that cannot read CSS variables
 * (Lightweight Charts, Recharts). Keep in sync with the @theme block in src/index.css.
 */
export const colors = {
  bg: '#0B0D0E',
  surface: '#121517',
  surface2: '#181C1F',
  border: '#23282C',
  text: '#E6E8EA',
  textMuted: '#9AA3AB',
  positive: '#10B981',
  positiveHover: '#34D399',
  negative: '#EF4444',
  warning: '#F59E0B',
  high: '#F97316',
  neutral: '#64748B',
} as const

export const fonts = {
  sans: "'Inter Variable', ui-sans-serif, system-ui, sans-serif",
  mono: "'JetBrains Mono Variable', ui-monospace, monospace",
} as const

export type DataNature = 'historical' | 'model_estimate' | 'simulated'
