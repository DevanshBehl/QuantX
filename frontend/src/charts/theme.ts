import { colors, fonts } from '../theme/tokens'

/** Shared Recharts styling (design.md §8): raised background, minimal grid, muted axes. */
export const axis = {
  stroke: colors.borderStrong,
  tick: { fill: colors.textFaint, fontSize: 11, fontFamily: fonts.sans },
  tickLine: false,
} as const

export const grid = { stroke: colors.border, strokeOpacity: 0.7, strokeDasharray: '0' } as const

export const tooltip = {
  contentStyle: {
    background: colors.surface2,
    border: `1px solid ${colors.borderStrong}`,
    borderRadius: 8,
    fontSize: 12,
    fontFamily: fonts.sans,
    color: colors.text,
    boxShadow: '0 16px 40px -12px rgb(0 0 0 / 0.9)',
    padding: '8px 10px',
  },
  labelStyle: { color: colors.textMuted, fontFamily: fonts.sans, marginBottom: 4 },
  itemStyle: { padding: '1px 0' },
  cursor: { stroke: colors.borderStrong, strokeDasharray: '3 3' },
} as const

/** An axis title (Recharts label prop). */
export const axisTitle = (value: string, position: 'insideBottom' | 'insideLeft' = 'insideBottom') =>
  position === 'insideLeft'
    ? { value, angle: -90, position, offset: 12, fill: colors.textFaint, fontSize: 11, style: { textAnchor: 'middle' as const } }
    : { value, position, offset: -2, fill: colors.textFaint, fontSize: 11 }

/** Charts draw themselves in once; under prefers-reduced-motion they appear at once. */
export const animate = {
  isAnimationActive: typeof window === 'undefined' || !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches,
  animationDuration: 1000,
  animationEasing: 'ease-out' as const,
}
