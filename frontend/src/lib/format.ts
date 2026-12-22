/** Number formatting used across pages. Null/NaN → an en dash. */
const DASH = '–'
const ok = (v: number | null | undefined): v is number => v !== null && v !== undefined && Number.isFinite(v)

export const pct = (v: number | null | undefined, digits = 1, signed = false) =>
  ok(v) ? `${signed && v > 0 ? '+' : ''}${(v * 100).toFixed(digits)}%` : DASH

export const num = (v: number | null | undefined, digits = 2) =>
  ok(v) ? v.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits }) : DASH

export const price = (v: number | null | undefined) =>
  ok(v) ? num(v, v >= 1000 ? 0 : v >= 1 ? 2 : 4) : DASH

/** ISO date `years` before `from` (YYYY-MM-DD). */
export function yearsBefore(from: string, years: number): string {
  const d = new Date(`${from}T00:00:00Z`)
  d.setUTCMonth(d.getUTCMonth() - Math.round(years * 12))
  return d.toISOString().slice(0, 10)
}

export const signClass = (v: number | null | undefined) =>
  !ok(v) || v === 0 ? 'text-text-muted' : v > 0 ? 'text-positive' : 'text-negative'
