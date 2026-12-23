import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { Page } from '../components/layout/Page'
import { PageHeader } from '../components/layout/PageHeader'
import { DecisionBadge, SASBadge, StatusBadge, type Decision } from '../components/ui/Badges'
import { Card } from '../components/ui/Card'
import { Button, InlineField } from '../components/ui/Controls'
import { Icon } from '../components/ui/Icon'
import { Term } from '../components/ui/InfoTip'
import { ProbabilityBar } from '../components/ui/ProbabilityBar'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { SortTh, Table, Td, Th, Tr } from '../components/ui/Table'
import { useAssets, useSignals } from '../hooks/useApi'
import { pct, price, signClass } from '../lib/format'
import { TERMS } from '../lib/glossary'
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

const DECISIONS: { value: Decision; label: string }[] = [
  { value: 'BUY', label: 'Buy' }, { value: 'SELL', label: 'Sell' }, { value: 'HOLD', label: 'Hold' }, { value: 'NO_TRADE', label: 'No trade' },
]

export function Scanner() {
  const [decision, setDecision] = useState<Decision | ''>('')
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: 'symbol', desc: false })
  const signals = useSignals()
  const assets = useAssets()
  const navigate = useNavigate()
  const names = useMemo(() => Object.fromEntries((assets.data ?? []).map((a) => [a.symbol, a.name ?? ''])), [assets.data])

  const rows = useMemo(() => {
    const all = signals.data?.signals ?? []
    const q = query.trim().toUpperCase()
    const kept = all.filter((s) => (!decision || s.decision === decision) && (!q || s.symbol.includes(q) || (names[s.symbol] ?? '').toUpperCase().includes(q)))
    return [...kept].sort((a, b) => {
      const x = value(a, sort.key), y = value(b, sort.key)
      if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1
      const c = x < y ? -1 : x > y ? 1 : 0
      return sort.desc ? -c : c
    })
  }, [signals.data, decision, query, sort, names])

  const counts = signals.data?.counts
  const unreliable = signals.data?.signals.some((s) => !s.is_model_reliable)
  const by = (k: SortKey) => () => setSort((s) => ({ key: k, desc: s.key === k ? !s.desc : k !== 'symbol' }))
  const sortProps = (k: SortKey) => ({ active: sort.key === k, desc: sort.desc, onClick: by(k) })
  const chips = [
    ...(decision ? [{ label: `Decision: ${DECISIONS.find((d) => d.value === decision)?.label}`, clear: () => setDecision('') }] : []),
    ...(query.trim() ? [{ label: `Search: “${query.trim()}”`, clear: () => setQuery('') }] : []),
  ]

  return (
    <Page>
      <PageHeader title="Market Scanner" nature="model_estimate"
        subtitle="Every asset in the universe side by side: its latest price move, the model's direction probabilities for the next five trading days, the resulting decision and its anomaly score.">
        <label className="relative inline-flex items-center">
          <span className="sr-only">Search symbol</span>
          <Icon name="search" className="pointer-events-none absolute left-2.5 size-3.5 text-text-faint" />
          <input placeholder="Search asset or name" value={query} onChange={(e) => setQuery(e.target.value)} className="h-8 w-52 pl-8" />
        </label>
        <InlineField label="Decision">
          <select aria-label="Decision" value={decision} onChange={(e) => setDecision(e.target.value as Decision | '')} className="h-8">
            <option value="">All decisions</option>
            {DECISIONS.map((d) => <option key={d.value} value={d.value}>{d.label}{counts ? ` (${counts[d.value] ?? 0})` : ''}</option>)}
          </select>
        </InlineField>
      </PageHeader>

      {unreliable && (
        <div role="note" className="flex gap-3 rounded-lg border border-warning/30 bg-warning/5 px-4 py-3 text-[13px] text-text-muted">
          <Icon name="alert" className="mt-0.5 size-4 text-warning" />
          <span>
            <span className="font-medium text-text">The active model has not passed the reliability rule</span> (calibration error, skill over a
            naive forecast, reliability curves). Its probabilities are shown for research, but every decision is No trade until a model passes.
          </span>
        </div>
      )}

      {chips.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 text-xs" aria-label="Active filters">
          {chips.map((c) => (
            <button key={c.label} type="button" onClick={c.clear} aria-label={`Remove filter ${c.label}`}
              className="inline-flex h-7 items-center gap-1.5 rounded-full border border-border-strong bg-surface-2 pl-3 pr-2 text-text-muted hover:border-text-faint hover:text-text">
              {c.label} <Icon name="cross" className="size-3" />
            </button>
          ))}
          <Button variant="ghost" size="sm" onClick={() => { setDecision(''); setQuery('') }}><Icon name="reset" className="size-3" /> Reset</Button>
        </div>
      )}

      <Card flush title={`${rows.length} of ${signals.data?.signals.length ?? 0} assets`} nature="model_estimate"
        description={signals.data ? <>Daily data as of <span className="num">{signals.data.meta.data_as_of}</span> · model <span className="num">{signals.data.meta.model_version}</span> · forecast horizon 5 trading days · click a row to open the asset</> : undefined}>
        {signals.isError ? <div className="p-5"><ErrorState error={signals.error} /></div>
          : !signals.data ? <div className="p-5"><Skeleton className="h-96" /></div>
          : rows.length === 0 ? <Empty>No assets match the filters.</Empty>
          : (
            <div className="max-h-[calc(100vh-280px)] overflow-auto">
              <Table minWidth={1080} label="Assets">
                <thead className="sticky top-0 z-10 bg-surface text-left text-[11px] font-medium uppercase tracking-wide text-text-faint">
                  <tr className="border-b border-border">
                    <SortTh first label="Asset" {...sortProps('symbol')} />
                    <SortTh numeric label="Last close" {...sortProps('close')} />
                    <SortTh numeric label="Change, 1 day" {...sortProps('change_1d')} />
                    <SortTh numeric label="Change, 5 days" {...sortProps('change_5d')} />
                    <SortTh label="Direction probabilities, next 5 days" title={TERMS.probability} {...sortProps('p_up')} />
                    <SortTh label="Decision" {...sortProps('decision')} />
                    <SortTh label="Anomaly score" title={TERMS.sas} {...sortProps('sas')} />
                    <Th className="pr-5">Model status</Th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((s, i) => (
                    <Tr key={s.symbol} index={i} onClick={() => navigate(assetPath(s.symbol))}>
                      <Td first>
                        <Link to={assetPath(s.symbol)} className="font-medium hover:text-accent" onClick={(e) => e.stopPropagation()}>{s.symbol}</Link>
                        {names[s.symbol] && <span className="block max-w-44 truncate text-[11px] text-text-faint">{names[s.symbol]}</span>}
                      </Td>
                      <Td numeric>
                        {price(s.entry_reference_price)}
                        <span className="block text-[10.5px] text-text-faint">{s.as_of}</span>
                      </Td>
                      <Td numeric className={signClass(s.change_1d)}>{pct(s.change_1d, 2, true)}</Td>
                      <Td numeric className={signClass(s.change_5d)}>{pct(s.change_5d, 2, true)}</Td>
                      <Td><ProbabilityBar p={s.probabilities} compact /></Td>
                      <Td title={s.explanation}><DecisionBadge decision={s.decision as Decision} /></Td>
                      <Td><SASBadge score={s.manipulation_risk.score} category={s.manipulation_risk.category} /></Td>
                      <Td className="pr-5">
                        <span className="flex gap-1">
                          {s.prediction_status === 'ABSTAIN' && <StatusBadge status="ABSTAINED" title={`The model declined to predict: ${s.abstain_reasons.join(', ')}`} />}
                          {!s.is_model_reliable && <StatusBadge status="UNRELIABLE" title="The model failed the reliability rule" />}
                        </span>
                      </Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            </div>
          )}
      </Card>
      <p className="text-xs text-text-faint">
        <Term tip={TERMS.probability}>How to read the probabilities</Term> · <Term tip={TERMS.sas}>What the anomaly score means</Term>
      </p>
    </Page>
  )
}
