/** Anomaly categories: the more serious, the brighter (LOW dim → CRITICAL white). */
export type Category = 'LOW' | 'MODERATE' | 'HIGH' | 'CRITICAL'

export const CATEGORY_BAR: Record<Category, string> = {
  LOW: 'bg-white/30', MODERATE: 'bg-white/50', HIGH: 'bg-white/75', CRITICAL: 'bg-white',
}
