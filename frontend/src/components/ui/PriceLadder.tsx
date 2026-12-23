import { pct, price } from '../../lib/format'

/**
 * Target, entry and stop as a vertical ladder, with each level's distance from the entry and the
 * reward and risk in multiples of the risk (R). Long positions only (shorts are not simulated).
 */
export function PriceLadder({ entry, stop, target }: { entry: number; stop: number | null; target: number | null }) {
  if (stop === null || target === null) {
    return <p className="text-xs text-text-faint">No stop or target: there is no ATR estimate for this day.</p>
  }
  const risk = entry - stop
  const rungs = [
    { label: 'Take-profit target', value: target, tone: 'text-positive', dot: 'bg-positive', note: risk > 0 ? `${((target - entry) / risk).toFixed(1)} × the risk` : '' },
    { label: 'Entry (last close)', value: entry, tone: 'text-text', dot: 'bg-text-muted', note: '' },
    { label: 'Stop-loss', value: stop, tone: 'text-negative', dot: 'bg-negative', note: 'the risk' },
  ]
  const span = target - stop || 1
  return (
    <div className="flex gap-4" role="img" aria-label={`Target ${price(target)}, entry ${price(entry)}, stop ${price(stop)}`}>
      <div className="relative w-2 shrink-0 rounded-full bg-surface-2" style={{ height: 132 }} aria-hidden="true">
        <div className="absolute inset-x-0 top-0 origin-bottom animate-fade rounded-t-full bg-positive/40" style={{ height: `${((target - entry) / span) * 100}%` }} />
        <div className="absolute inset-x-0 bottom-0 rounded-b-full bg-negative/40" style={{ height: `${((entry - stop) / span) * 100}%` }} />
      </div>
      <ul className="flex flex-1 flex-col justify-between" style={{ height: 132 }} aria-hidden="true">
        {rungs.map((r) => (
          <li key={r.label} className="flex items-baseline justify-between gap-2">
            <span className="flex items-center gap-1.5 text-xs text-text-muted">
              <span className={`size-1.5 rounded-full ${r.dot}`} />
              {r.label}
            </span>
            <span className="text-right">
              <span className={`num text-[13px] ${r.tone}`}>{price(r.value)}</span>
              <span className="num ml-2 text-[11px] text-text-faint">
                {r.label.startsWith('Entry') ? 'reference' : `${pct(r.value / entry - 1, 1, true)} · ${r.note}`}
              </span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}
