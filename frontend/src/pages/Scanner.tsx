import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'

import { PageHeader } from '../components/layout/PageHeader'
import { Card } from '../components/ui/Card'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { useSignals } from '../hooks/useApi'
import { pct, price, signClass } from '../lib/format'
import type { Decision, Signal } from '../services/endpoints'

const DECISION_STYLE: Record<Decision, string> = {
  BUY: 'border-positive text-positive',
  SELL: 'border-negative text-negative',
  HOLD: 'border-neutral text-text-muted',
  NO_TRADE: 'border-warning text-warning',
}
const CATEGORY_COLOR: Record<string, string> = {
  LOW: 'bg-positive', MODERATE: 'bg-warning', HIGH: 'bg-high', CRITICAL: 'bg-negative',
}

export function DecisionChip({ decision }: { decision: Decision }) {
  return (
    <span className={`inline-block rounded border px-1.5 py-0.5 text-[11px] font-semibold ${DECISION_STYLE[decision]}`}>
      {decision.replace('_', ' ')}
    </span>
  )
}

function ProbBars({ p }: { p: Signal['probabilities'] }) {
  const parts = [
    { k: 'UP', v: p.up, c: 'bg-positive' },
    { k: 'SIDE', v: p.sideways, c: 'bg-neutral' },
    { k: 'DOWN', v: p.down, c: 'bg-negative' },
  ]
  return (
    <div className="w-40">
      <div className="flex h-2 overflow-hidden rounded" aria-hidden="true">
        {parts.map((x) => <div key={x.k} className={x.c} style={{ width: `${x.v * 100}%` }} />)}
      </div>
      <div className="num mt-0.5 flex justify-between text-[10px] text-text-muted">
        {parts.map((x) => <span key={x.k}>{x.k} {(x.v * 100).toFixed(0)}</span>)}
      </div>
    </div>
  )
}

function SasGauge({ risk }: { risk: Signal['manipulation_risk'] }) {
  if (risk.score === null || risk.score === undefined) return <span className="text-text-muted">–</span>
  const cat = risk.category ?? 'LOW'
  return (
    <div className="flex items-center gap-2" title={`${cat} suspicion`}>
      <div className="h-1.5 w-16 overflow-hidden rounded bg-surface-2" aria-hidden="true">
        <div className={CATEGORY_COLOR[cat]} style={{ width: `${risk.score}%`, height: '100%' }} />
      </div>
      <span className="num text-xs">{risk.score.toFixed(0)}</span>
      <span className="text-[10px] text-text-muted">{cat}</span>
    </div>
  )
}

type SortKey = 'symbol' | 'close' | 'change_1d' | 'change_5d' | 'p_up' | 'p_down' | 'sas' | 'decision'
const value = (s: Signal, k: SortKey): number | string => {
  switch (k) {
    case 'symbol': return s.symbol
    case 'close': return s.entry_reference_price
    case 'change_1d': return s.change_1d ?? -Infinity
    case 'change_5d': return s.change_5d ?? -Infinity
    case 'p_up': return s.probabilities.up
    case 'p_down': return s.probabilities.down
    case 'sas': return s.manipulation_risk.score ?? -1
    case 'decision': return s.decision
  }
}

const COLUMNS: { key: SortKey; label: string; numeric?: boolean }[] = [
  { key: 'symbol', label: 'Symbol' },
  { key: 'close', label: 'Last close', numeric: true },
  { key: 'change_1d', label: '1d', numeric: true },
  { key: 'change_5d', label: '5d', numeric: true },
  { key: 'p_up', label: 'P(UP / SIDE / DOWN)' },
  { key: 'decision', label: 'Decision' },
  { key: 'sas', label: 'Anomaly score' },
]

export function Scanner() {
  const [decision, setDecision] = useState<Decision | ''>('')
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: 'symbol', desc: false })
  const signals = useSignals()

  const rows = useMemo(() => {
    const all = signals.data?.signals ?? []
    const q = query.trim().toUpperCase()
    const kept = all.filter((s) => (!decision || s.decision === decision) && (!q || s.symbol.includes(q)))
    return [...kept].sort((a, b) => {
      const x = value(a, sort.key), y = value(b, sort.key)
      const c = x < y ? -1 : x > y ? 1 : 0
      return sort.desc ? -c : c
    })
  }, [signals.data, decision, query, sort])

  const counts = signals.data?.counts
  const unreliable = signals.data?.signals.some((s) => !s.is_model_reliable)
  const header = (k: SortKey) => setSort((s) => ({ key: k, desc: s.key === k ? !s.desc : k !== 'symbol' }))

  return (
    <section className="space-y-4 p-6">
      <PageHeader
        title="Market Scanner"
        nature="model_estimate"
        subtitle={signals.data ? `Latest signal per asset · data as of ${signals.data.meta.data_as_of} · model ${signals.data.meta.model_version}` : 'Latest signal per asset'}
      >
        <label className="sr-only" htmlFor="scanner-search">Search symbol</label>
        <input
          id="scanner-search"
          placeholder="Search symbol"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="w-36 rounded border border-border bg-surface-2 px-2 py-1 text-sm"
        />
        <label className="sr-only" htmlFor="scanner-decision">Decision</label>
        <select
          id="scanner-decision"
          value={decision}
          onChange={(e) => setDecision(e.target.value as Decision | '')}
          className="rounded border border-border bg-surface-2 px-2 py-1 text-sm"
        >
          <option value="">All decisions</option>
          {(['BUY', 'SELL', 'HOLD', 'NO_TRADE'] as const).map((d) => (
            <option key={d} value={d}>{d.replace('_', ' ')}{counts ? ` (${counts[d] ?? 0})` : ''}</option>
          ))}
        </select>
      </PageHeader>

      {unreliable && (
        <div role="note" className="rounded-md border border-warning/40 bg-warning/10 p-3 text-sm">
          The active model has not passed the reliability rule (calibration error, skill over a
          naive forecast, reliability curves). Its probabilities are shown, but every decision is
          NO TRADE until a model passes.
        </div>
      )}

      <Card>
        {signals.isError ? <ErrorState error={signals.error} />
          : !signals.data ? <Skeleton className="h-96" />
          : rows.length === 0 ? <Empty>No assets match the filters.</Empty>
          : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border text-left text-xs text-text-muted">
                    {COLUMNS.map((c) => (
                      <th key={c.key} className={`px-2 py-2 font-medium ${c.numeric ? 'text-right' : ''}`}
                          aria-sort={sort.key === c.key ? (sort.desc ? 'descending' : 'ascending') : 'none'}>
                        <button type="button" onClick={() => header(c.key)} className="hover:text-text">
                          {c.label}{sort.key === c.key ? (sort.desc ? ' ↓' : ' ↑') : ''}
                        </button>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((s) => (
                    <tr key={s.symbol} className="border-b border-border/60 hover:bg-surface-2">
                      <td className="px-2 py-2 font-medium">
                        <Link to={`/asset/${s.symbol}`} className="hover:text-positive">{s.symbol}</Link>
                      </td>
                      <td className="num px-2 py-2 text-right">{price(s.entry_reference_price)}</td>
                      <td className={`num px-2 py-2 text-right ${signClass(s.change_1d)}`}>{pct(s.change_1d, 2, true)}</td>
                      <td className={`num px-2 py-2 text-right ${signClass(s.change_5d)}`}>{pct(s.change_5d, 2, true)}</td>
                      <td className="px-2 py-2"><ProbBars p={s.probabilities} /></td>
                      <td className="px-2 py-2" title={s.explanation}><DecisionChip decision={s.decision} /></td>
                      <td className="px-2 py-2"><SasGauge risk={s.manipulation_risk} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
      </Card>
    </section>
  )
}
