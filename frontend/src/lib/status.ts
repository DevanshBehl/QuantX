/** Anomaly category styling shared by badges and tables (LOW neutral → CRITICAL negative). */
export type Category = 'LOW' | 'MODERATE' | 'HIGH' | 'CRITICAL'

export const CATEGORY_BAR: Record<Category, string> = {
  LOW: 'bg-neutral', MODERATE: 'bg-warning-mark', HIGH: 'bg-high-mark', CRITICAL: 'bg-negative',
}
