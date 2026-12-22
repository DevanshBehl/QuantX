import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { PageHeader } from '../components/layout/PageHeader'
import { DecisionBadge, SASBadge, StatusBadge, type Decision } from '../components/ui/Badges'
import { Card } from '../components/ui/Card'
import { Icon } from '../components/ui/Icon'
import { ProbabilityBar } from '../components/ui/ProbabilityBar'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { useSignals } from '../hooks/useApi'
import { pct, price, signClass } from '../lib/format'
import type { Signal } from '../services/endpoints'
import { assetPath } from './registry'

type SortKey = 'symbol' | 'close' | 'change_1d' | 'change_5d' | 'p_up' | 'sas' | 'decision'

/** Sort value; missing numbers sort last in either direction. */
const value = (s: Signal, k: SortKey): number | string | null => {
  switch (k) {
    case 'symbol': return s.symbol
    case 'close': return s.entry_reference_price
    case 'change_1d': return s.change_1d ?? null
    case 'change_5d': return s.change_5d ?? null
    case 'p_up': return s.probabilities.up
    case 'sas': return s.manipulation_risk.score ?? null
    case 'decision': return s.decision
  }
}

const COLUMNS: { key: SortKey; label: string; numeric?: boolean }[] = [
  { key: 'symbol', label: 'Symbol' },
  { key: 'close', label: 'Last close', numeric: true },
  { key: 'change_1d', label: '1 day', numeric: true },
  { key: 'change_5d', label: '5 days', numeric: true },
  { key: 'p_up', label: 'P(UP / SIDE / DOWN)' },
  { key: 'decision', label: 'Decision' },
  { key: 'sas', label: 'Anomaly score (SAS)' },
]

export function Scanner() {
  const [decision, setDecision] = useState<Decision | ''>('')
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: 'symbol', desc: false })
  const signals = useSignals()
  const navigate = useNavigate()

  const rows = useMemo(() => {
    const all = signals.data?.signals ?? []
    const q = query.trim().toUpperCase()
    const kept = all.filter((s) => (!decision || s.decision === decision) && (!q || s.symbol.includes(q)))
    return [...kept].sort((a, b) => {
      const x = value(a, sort.key), y = value(b, sort.key)
      if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1
      const c = x < y ? -1 : x > y ? 1 : 0
      return sort.desc ? -c : c
    })
  }, [signals.data, decision, query, sort])

  const counts = signals.data?.counts
  const unreliable = signals.data?.signals.some((s) => !s.is_model_reliable)
  const header = (k: SortKey) => setSort((s) => ({ key: k, desc: s.key === k ? !s.desc : k !== 'symbol' }))
  const chips = [
    ...(decision ? [{ label: `Decision: ${decision.replace('_', ' ')}`, clear: () => setDecision('') }] : []),
    ...(query.trim() ? [{ label: `Symbol contains “${query.trim().toUpperCase()}”`, clear: () => setQuery('') }] : []),
  ]

  return (
    <section className="space-y-4 p-5">
      <PageHeader
        title="Market Scanner"
        nature="model_estimate"
        subtitle="The latest daily estimate, decision and anomaly score for every asset in the universe."
      >
        <label className="flex items-center gap-1.5 text-xs text-text-faint">
          <span className="sr-only">Search symbol</span>
          <Icon name="search" />
          <input placeholder="Search symbol" value={query} onChange={(e) => setQuery(e.target.value)} className="w-36" />
        </label>
        <label className="flex items-center gap-1.5 text-xs text-text-faint">
          Decision
          <select value={decision} onChange={(e) => setDecision(e.target.value as Decision | '')}>
            <option value="">All decisions</option>
            {(['BUY', 'SELL', 'HOLD', 'NO_TRADE'] as const).map((d) => (
              <option key={d} value={d}>{d.replace('_', ' ')}{counts ? ` (${counts[d] ?? 0})` : ''}</option>
            ))}
          </select>
        </label>
      </PageHeader>

      {unreliable && (
        <div role="note" className="flex gap-2 rounded-md border border-warning/30 bg-warning/5 px-3 py-2 text-xs text-text-muted">
          <Icon name="alert" className="mt-px size-3.5 text-warning" />
          <span>
            The active model has not passed the reliability rule (calibration error, skill over a naive
            forecast, reliability curves). Its probabilities are shown, but every decision is NO TRADE
            until a model passes.
          </span>
        </div>
      )}

      {chips.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 text-xs" aria-label="Active filters">
          {chips.map((c) => (
            <button key={c.label} type="button" onClick={c.clear} className="inline-flex items-center gap-1 rounded-[5px] border border-border-strong px-2 py-0.5 text-text-muted hover:text-text" aria-label={`Remove filter ${c.label}`}>
              {c.label} <Icon name="cross" className="size-3" />
            </button>
          ))}
          <button type="button" onClick={() => { setDecision(''); setQuery('') }} className="inline-flex items-center gap-1 text-text-faint hover:text-text">
            <Icon name="reset" className="size-3" /> Reset
          </button>
        </div>
      )}

      <Card
        flush
        title={`${rows.length} of ${signals.data?.signals.length ?? 0} assets`}
        nature="model_estimate"
        description={signals.data ? <>Daily data as of <span className="num">{signals.data.meta.data_as_of}</span> · model <span className="num">{signals.data.meta.model_version}</span> · horizon 5 trading days</> : undefined}
      >
        {signals.isError ? <div className="p-4"><ErrorState error={signals.error} /></div>
          : !signals.data ? <div className="p-4"><Skeleton className="h-96" /></div>
          : rows.length === 0 ? <Empty>No assets match the filters.</Empty>
          : (
            <div className="max-h-[calc(100vh-260px)] overflow-auto">
              <table className="w-full min-w-[1000px] whitespace-nowrap text-[13px]">
                <thead className="sticky top-0 z-10 bg-surface">
                  <tr className="border-b border-border text-left text-[11px] text-text-faint">
                    {COLUMNS.map((c, i) => (
                      <th key={c.key} scope="col" className={`py-2 font-medium ${i === 0 ? 'px-4' : 'px-2'} ${c.numeric ? 'text-right' : ''}`}
                          aria-sort={sort.key === c.key ? (sort.desc ? 'descending' : 'ascending') : 'none'}>
                        <button type="button" onClick={() => header(c.key)} className="hover:text-text">
                          {c.label}{sort.key === c.key ? (sort.desc ? ' ↓' : ' ↑') : ''}
                        </button>
                      </th>
                    ))}
                    <th scope="col" className="px-4 py-2 font-medium">State</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((s) => (
                    <tr key={s.symbol} className="cursor-pointer border-b border-border/60 hover:bg-surface-2" onClick={() => navigate(assetPath(s.symbol))}>
                      <td className="px-4 py-1.5 font-medium">
                        <Link to={assetPath(s.symbol)} className="hover:text-accent" onClick={(e) => e.stopPropagation()}>{s.symbol}</Link>
                      </td>
                      <td className="num px-2 py-1.5 text-right">
                        {price(s.entry_reference_price)}
                        <span className="block text-[10px] text-text-faint">{s.as_of}</span>
                      </td>
                      <td className={`num px-2 py-1.5 text-right ${signClass(s.change_1d)}`}>{pct(s.change_1d, 2, true)}</td>
                      <td className={`num px-2 py-1.5 text-right ${signClass(s.change_5d)}`}>{pct(s.change_5d, 2, true)}</td>
                      <td className="px-2 py-1.5"><ProbabilityBar p={s.probabilities} compact /></td>
                      <td className="px-2 py-1.5" title={s.explanation}><DecisionBadge decision={s.decision as Decision} /></td>
                      <td className="px-2 py-1.5"><SASBadge score={s.manipulation_risk.score} category={s.manipulation_risk.category} /></td>
                      <td className="px-4 py-1.5">
                        <span className="flex gap-1">
                          {s.prediction_status === 'ABSTAIN' && <StatusBadge status="ABSTAINED" title={s.abstain_reasons.join(', ')} />}
                          {!s.is_model_reliable && <StatusBadge status="UNRELIABLE" title="Model failed the reliability rule" />}
                        </span>
                      </td>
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
