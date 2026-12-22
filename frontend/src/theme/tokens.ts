/**
 * Design tokens (design.md §3) as JS values, for chart libraries that cannot read CSS variables
 * (Lightweight Charts, Recharts). Keep in sync with the @theme block in src/index.css.
 */
export const colors = {
  bg: '#090B0D',
  surface: '#101417',
  surface2: '#171D21',
  input: '#0D1114',
  border: '#283137',
  borderStrong: '#39454B',
  text: '#E7ECEF',
  textMuted: '#A0ABB2',
  textFaint: '#718087',
  accent: '#10B981',
  accentSoft: '#12372B',
  positive: '#34D399',
  negative: '#F87171',
  warning: '#F59E0B',
  high: '#FB923C',
  info: '#60A5FA',
  neutral: '#94A3A8',
} as const

export const fonts = {
  sans: "'Inter Variable', ui-sans-serif, system-ui, sans-serif",
  mono: "'JetBrains Mono Variable', ui-monospace, monospace",
} as const

export type DataNature = 'historical' | 'model_estimate' | 'simulated'
