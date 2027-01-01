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

/**
 * One colour per meaning, used by every chart and its legend (so "Up", "Strategy" or "SMA 20" is
 * the same colour everywhere).
 */
export const series = {
  up: colors.positive,
  down: colors.negative,
  sideways: colors.neutral,
  strategy: colors.info,
  benchmark: colors.neutral,
  sma20: '#60A5FA',
  sma50: '#A78BFA',
  ema12: '#FBBF24',
  ema26: '#F472B6',
  bollinger: '#94A3A8',
  rsi: colors.warning,
  macd: '#60A5FA',
  macdSignal: '#FBBF24',
  vol20: colors.warning,
  vol60: colors.info,
  atr: colors.neutral,
  drawdown: colors.negative,
  anomaly: colors.warning,
} as const

/** Distinct line colours for the index comparison, in the order the indices are listed. */
export const indexPalette = ['#FBBF24', '#F472B6', '#FB923C', '#60A5FA', '#34D399', '#A78BFA', '#22D3EE', '#F87171'] as const
