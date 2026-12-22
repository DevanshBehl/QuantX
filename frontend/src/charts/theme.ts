import { colors, fonts } from '../theme/tokens'

/** Shared Recharts styling (design.md §8): panel background, minimal grid, muted axes. */
export const axis = {
  stroke: colors.border,
  tick: { fill: colors.textFaint, fontSize: 11, fontFamily: fonts.mono },
  tickLine: false,
} as const

export const grid = { stroke: colors.surface2, strokeDasharray: '0' } as const

export const tooltip = {
  contentStyle: {
    background: colors.surface2,
    border: `1px solid ${colors.borderStrong}`,
    borderRadius: 6,
    fontSize: 12,
    fontFamily: fonts.mono,
    color: colors.text,
  },
  labelStyle: { color: colors.textMuted },
  cursor: { stroke: colors.borderStrong },
} as const

export const legend = { wrapperStyle: { fontSize: 11, color: colors.textMuted } } as const
