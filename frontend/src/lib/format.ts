/** Number formatting used across pages. Null/NaN → an en dash. */
const DASH = '–'
const ok = (v: number | null | undefined): v is number => v !== null && v !== undefined && Number.isFinite(v)

export const pct = (v: number | null | undefined, digits = 1, signed = false) =>
  ok(v) ? `${signed && v > 0 ? '+' : ''}${(v * 100).toFixed(digits)}%` : DASH

export const num = (v: number | null | undefined, digits = 2) =>
  ok(v) ? v.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits }) : DASH

export const price = (v: number | null | undefined) =>
  ok(v) ? num(v, v >= 1000 ? 0 : v >= 1 ? 2 : 4) : DASH

/** A whole amount of money in its own currency: $1,234 or ₹1,234. */
export const money = (v: number | null | undefined, currency = 'USD') =>
  ok(v) ? v.toLocaleString('en-US', { style: 'currency', currency, maximumFractionDigits: 0 }) : DASH

/** ISO date `years` before `from` (YYYY-MM-DD). */
export function yearsBefore(from: string, years: number): string {
  const d = new Date(`${from}T00:00:00Z`)
  d.setUTCMonth(d.getUTCMonth() - Math.round(years * 12))
  return d.toISOString().slice(0, 10)
}

/** The sign says which way; a rise is also drawn brighter than a fall. */
export const signClass = (v: number | null | undefined) =>
  !ok(v) || v === 0 ? 'text-text-muted' : v > 0 ? 'text-text' : 'text-text-faint'

/** ISO date `days` after `from` (negative for before). */
export function addDays(from: string, days: number): string {
  const d = new Date(`${from}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + days)
  return d.toISOString().slice(0, 10)
}

/** Probability as a percentage with one decimal (0.4567 → 45.7%). */
export const prob = (v: number | null | undefined) => pct(v, 1)

/** A z-score or ratio with sign. */
export const signed = (v: number | null | undefined, digits = 1) =>
  ok(v) ? `${v > 0 ? '+' : ''}${v.toFixed(digits)}` : DASH

export const humanize = (code: string) => code.replaceAll('_', ' ').toLowerCase().replace(/^\w/, (c) => c.toUpperCase())
