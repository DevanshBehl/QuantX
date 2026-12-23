import { colors } from '../theme/tokens'
import type { LegendItem } from './Legend'

/** The legend shared by the three per-class reliability diagrams (shown once above them). */
export const RELIABILITY_LEGEND: LegendItem[] = [
  { label: 'After calibration (used)', color: colors.info },
  { label: 'Before calibration', color: colors.neutral },
  { label: 'Perfect calibration', color: colors.borderStrong, kind: 'dashed' },
]
