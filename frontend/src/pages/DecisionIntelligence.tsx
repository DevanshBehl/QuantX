import { useCallback, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { Page } from '../components/layout/Page'
import { PageHeader } from '../components/layout/PageHeader'
import { DecisionBadge, ReliabilityBadge, SASBadge, StatusBadge, type Decision } from '../components/ui/Badges'
import { Card } from '../components/ui/Card'
import { Button, InlineField } from '../components/ui/Controls'
import { Icon } from '../components/ui/Icon'
import { Term } from '../components/ui/InfoTip'
import { MetricGrid, MetricValue } from '../components/ui/Metric'
import { PriceLadder } from '../components/ui/PriceLadder'
import { ProbabilityBar } from '../components/ui/ProbabilityBar'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { Table, Td, Th, THead, Tr } from '../components/ui/Table'
import { ThresholdDrawer } from '../components/ui/ThresholdDrawer'
import { type ThresholdOverrides, useAssets, useSignal, useSignals } from '../hooks/useApi'
import { num, pct } from '../lib/format'
import { ABSTAIN_REASONS, codeTitle, DECISION_REASONS, plainWords, TERMS, THRESHOLD_LABELS } from '../lib/glossary'
import type { Signal } from '../services/endpoints'
import { APP, assetPath } from './registry'

const HORIZON_DAYS = 5
const DECISION_WORD: Record<string, string> = { BUY: 'Buy', SELL: 'Sell', HOLD: 'Hold', NO_TRADE: 'No trade' }

interface Condition { label: string; tip: string; value: string; rule: string; ok: boolean | null }

/**
 * The buy conditions evaluated on the returned numbers and the thresholds the engine reports it
 * used, so a reader can see which gate stopped a trade. The engine's own reason codes remain
 * the authority; this table only lays the numbers side by side.
 */
function buyConditions(s: Signal): Condition[] {
  const t = s.thresholds_used
  const p = s.probabilities
  const sas = s.manipulation_risk.score
  const has = (v: number | null | undefined): v is number => v !== null && v !== undefined
  return [
    { label: 'Model reliable', tip: TERMS.reliability, value: s.is_model_reliable ? 'yes' : 'no', rule: 'passed the reliability rule', ok: s.is_model_reliable },
    { label: 'Prediction made', tip: TERMS.abstention, value: s.prediction_status === 'OK' ? 'yes' : 'abstained', rule: 'no reason to abstain', ok: s.prediction_status === 'OK' },
    { label: 'Anomaly score', tip: TERMS.sas, value: has(sas) ? sas.toFixed(0) : 'n/a', rule: `below ${t.sas_veto}`, ok: has(sas) ? sas < (t.sas_veto ?? 65) : null },
    { label: 'Probability of up', tip: TERMS.probability, value: pct(p.up), rule: `at least ${pct(t.theta_buy, 0)}`, ok: p.up >= (t.theta_buy ?? 1) },
    { label: 'Up minus down', tip: 'The probability of up minus the probability of down: how clearly the model leans up.', value: pct(p.up - p.down), rule: `at least ${pct(t.delta, 0)}`, ok: p.up - p.down >= (t.delta ?? 1) },
    { label: 'Expected return after costs', tip: TERMS.expectedReturn, value: pct(s.expected_return_net, 2, true), rule: `at least ${pct(t.rho_min, 1)}`, ok: has(s.expected_return_net) ? s.expected_return_net >= (t.rho_min ?? 1) : null },
    { label: 'Risk / reward', tip: TERMS.rr, value: num(s.risk_reward, 2), rule: `at least ${num(t.min_rr, 1)}`, ok: has(s.risk_reward) ? s.risk_reward >= (t.min_rr ?? 99) - 1e-9 : null },
  ]
}

function Rationale({ s }: { s: Signal }) {
  const noTrade = s.decision === 'NO_TRADE'
  return (
    <Card title="Why this decision" description="The engine's reasons, in the order it applied its rules.">
      {noTrade && (
        <div className="mb-4 flex gap-3 rounded-lg border border-border-strong bg-surface-2 p-4 text-[13px]">
          <Icon name="pause" className="mt-0.5 size-4 text-text-muted" />
          <p>
            <span className="font-medium">The engine abstained.</span>{' '}
            <span className="text-text-muted">No trade is a valid outcome: the evidence was not strong or trustworthy enough to act on.</span>
          </p>
        </div>
      )}
      <ol className="relative space-y-4 before:absolute before:bottom-2 before:left-[11px] before:top-2 before:w-px before:bg-border">
        {s.reasons.map((r, i) => (
          <li key={r} className="relative flex gap-3 text-[13px] animate-enter" style={{ animationDelay: `${i * 70}ms` }}>
            <span className="num relative z-10 flex size-6 shrink-0 items-center justify-center rounded-full border border-border-strong bg-surface text-[11px] text-text-muted">{i + 1}</span>
            <span className="pt-0.5">
              <span className="font-medium" title={`Reason code ${r}`}>{codeTitle(r)}</span>
              <span className="mt-0.5 block text-text-muted">{DECISION_REASONS[r] ?? r}</span>
            </span>
          </li>
        ))}
      </ol>
      {s.abstain_reasons.length > 0 && (
        <div className="mt-5 border-t border-border pt-4">
          <p className="eyebrow mb-2">Why the model declined to predict</p>
          <ul className="space-y-1.5 text-xs text-text-muted">
            {s.abstain_reasons.map((r) => (
              <li key={r}><span className="font-medium text-text">{codeTitle(r)}</span>: {ABSTAIN_REASONS[r] ?? r}</li>
            ))}
          </ul>
        </div>
      )}
      <p className="mt-5 border-t border-border pt-4 text-[13px] leading-relaxed text-text-muted">{plainWords(s.explanation)}</p>
    </Card>
  )
}

function Detail({ symbol, overrides, setOverrides }: {
  symbol: string
  overrides: ThresholdOverrides
  setOverrides: (o: ThresholdOverrides) => void
}) {
  const [drawer, setDrawer] = useState(false)
  const close = useCallback(() => setDrawer(false), [])
  const frozen = useSignal(symbol)
  const q = useSignal(symbol, overrides)
  const exploring = Object.keys(overrides).length > 0
  if (q.isError) return <ErrorState error={q.error} />
  if (!q.data || !frozen.data) return <Skeleton className="h-96" />
  const s = q.data
  const conds = buyConditions(s)
  const levelsNote = s.decision === 'BUY' || s.decision === 'SELL'
    ? 'Reference levels for a simulated position; no order is placed.'
    : 'Shown for reference only: no position is taken on this decision.'
  return (
    <div className="space-y-5 animate-fade">
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-xl font-semibold tracking-tight">{s.symbol}</span>
            <DecisionBadge decision={s.decision as Decision} />
            <ReliabilityBadge reliable={s.is_model_reliable} />
            {s.in_sample && <StatusBadge status="IN-SAMPLE" title="The model was fitted on this period; not a forecast." />}
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <Button size="sm" onClick={() => setDrawer(true)} aria-haspopup="dialog">
              Thresholds{exploring && ' (modified)'}
            </Button>
            <Link to={assetPath(s.symbol)} className="rounded-md px-2 py-1 text-accent hover:bg-surface-2">Chart →</Link>
            <Link to={`${APP}/predictions/${s.symbol}`} className="rounded-md px-2 py-1 text-accent hover:bg-surface-2">Forecast →</Link>
            <Link to={`${APP}/surveillance/${s.symbol}`} className="rounded-md px-2 py-1 text-accent hover:bg-surface-2">Anomalies →</Link>
          </div>
        </div>
        <p className="mt-2 text-xs text-text-faint">
          Decision after the close of <span className="num text-text-muted">{s.as_of}</span>, for the next {HORIZON_DAYS} trading days, using model <span className="num">{s.model_version}</span>.
        </p>
        {exploring && (
          <div role="status" className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-info/40 bg-info/5 px-4 py-3 text-xs animate-enter">
            <span className="text-text-muted">
              <span className="font-medium text-info">Exploring thresholds.</span> This decision uses{' '}
              {Object.entries(overrides).map(([k, v]) => `${THRESHOLD_LABELS[k as keyof typeof THRESHOLD_LABELS]?.toLowerCase() ?? k} = ${v}`).join(', ')} instead of the frozen values. The
              system's own decision is <span className="font-medium text-text">{DECISION_WORD[frozen.data.decision]}</span>.
            </span>
            <Button size="sm" variant="ghost" onClick={() => setOverrides({})}>Reset to frozen</Button>
          </div>
        )}
      </Card>
      {drawer && <ThresholdDrawer frozen={frozen.data.thresholds_used} value={overrides} onApply={setOverrides} onClose={close} />}

      <div className="grid gap-5 2xl:grid-cols-2">
        <Rationale s={s} />
        <Card title="Buy conditions" nature="model_estimate" info={TERMS.thresholds} description="Every condition with the threshold the engine used. All must hold for a buy." flush>
          <Table label="Buy conditions">
            <THead>
              <Th first>Condition</Th><Th numeric>Value</Th><Th>Needs</Th><Th numeric className="pr-5">Result</Th>
            </THead>
            <tbody>
              {conds.map((c, i) => (
                <Tr key={c.label} index={i}>
                  <Td first className="text-text-muted"><Term tip={c.tip}>{c.label}</Term></Td>
                  <Td numeric>{c.value}</Td>
                  <Td className="text-xs text-text-faint">{c.rule}</Td>
                  <Td numeric className="pr-5">
                    {c.ok === null ? <span className="text-xs text-text-faint">n/a</span>
                      : <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ${c.ok ? 'bg-positive/15 text-positive' : 'bg-negative/15 text-negative'}`}>
                        <Icon name={c.ok ? 'check' : 'cross'} className="size-3" />{c.ok ? 'pass' : 'fail'}
                      </span>}
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
          <p className="px-5 py-3 text-[11px] text-text-faint">
            A sell mirrors these with the probability of down at least {pct(s.thresholds_used.theta_sell, 0)}. An RSI above 80 blocks a buy and below 20 blocks a sell.
          </p>
        </Card>
      </div>

      <div className="grid grid-cols-[minmax(0,1fr)] gap-5 md:grid-cols-2 2xl:grid-cols-3">
        <Card title="Probabilities" nature="model_estimate" info={TERMS.probability}>
          <ProbabilityBar p={s.probabilities} />
          <div className="mt-5 border-t border-border pt-4">
            <MetricGrid>
              <MetricValue label="Expected return" value={pct(s.expected_return_gross, 2, true)} hint={TERMS.expectedReturn} />
              <MetricValue label="After costs" value={pct(s.expected_return_net, 2, true)} hint="Expected return minus round-trip trading costs" />
              <MetricValue label="Round-trip costs" value={pct(s.costs_used.round_trip, 2)} hint={`${s.costs_used.commission_bps} basis points commission + ${s.costs_used.slippage_bps} slippage, each way`} />
            </MetricGrid>
          </div>
        </Card>
        <Card title="Levels and size" nature="simulated" description={levelsNote}>
          <PriceLadder entry={s.entry_reference_price} stop={s.stop_loss ?? null} target={s.take_profit ?? null} />
          <div className="mt-5 border-t border-border pt-4">
            <MetricGrid>
              <MetricValue label="Risk / reward" value={num(s.risk_reward, 2)} hint={TERMS.rr} />
              <MetricValue label="Position size" value={pct(s.position_size_pct, 1)} hint="Share of simulated equity" />
            </MetricGrid>
            <p className="mt-3 text-[11px] text-text-faint">A simulated entry fills at the next open; the stop and target are then set around that fill.</p>
          </div>
        </Card>
        <Card title="Anomaly risk" nature="model_estimate" info={TERMS.sas}>
          <SASBadge score={s.manipulation_risk.score} category={s.manipulation_risk.category} />
          <p className="mt-4 text-xs leading-relaxed text-text-faint">
            A score of {s.thresholds_used.sas_veto} or more blocks trading; {s.thresholds_used.sas_caution} or more halves the position size. An anomaly is not proof of manipulation.
          </p>
        </Card>
      </div>
    </div>
  )
}

export function DecisionIntelligence() {
  const { symbol } = useParams()
  const navigate = useNavigate()
  const [filter, setFilter] = useState<Decision | ''>('')
  const [overrides, setOverrides] = useState<ThresholdOverrides>({})
  const signals = useSignals()
  const assets = useAssets()
  const names = useMemo(() => Object.fromEntries((assets.data ?? []).map((a) => [a.symbol, a.name ?? ''])), [assets.data])
  const list = useMemo(
    () => (signals.data?.signals ?? []).filter((s) => !filter || s.decision === filter).sort((a, b) => a.symbol.localeCompare(b.symbol)),
    [signals.data, filter],
  )
  const sym = symbol?.toUpperCase() ?? list[0]?.symbol
  const counts = signals.data?.counts

  return (
    <Page>
      <PageHeader title="Decision Intelligence" nature="model_estimate"
        subtitle="Buy, sell, hold or no trade for each asset, with every condition and reason behind it. Decisions are simulated; nothing is executed.">
        <InlineField label="Decision">
          <select aria-label="Decision" value={filter} onChange={(e) => setFilter(e.target.value as Decision | '')} className="h-8">
            <option value="">All ({signals.data?.signals.length ?? 0})</option>
            {(['BUY', 'SELL', 'HOLD', 'NO_TRADE'] as const).map((d) => (
              <option key={d} value={d}>{DECISION_WORD[d]} ({counts?.[d] ?? 0})</option>
            ))}
          </select>
        </InlineField>
      </PageHeader>

      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-5 lg:grid-cols-[280px_minmax(0,1fr)]">
        <Card title="Assets" description={signals.data ? <>Decisions as of <span className="num">{signals.data.meta.data_as_of}</span></> : undefined} flush>
          {signals.isError ? <div className="p-5"><ErrorState error={signals.error} /></div>
            : !signals.data ? <div className="p-5"><Skeleton className="h-96" /></div>
            : list.length === 0 ? <Empty>No assets with this decision.</Empty>
            : (
              <ul className="max-h-56 overflow-auto py-1.5 lg:max-h-[760px]" aria-label="Signals by asset">
                {list.map((s, i) => (
                  <li key={s.symbol} className="animate-enter" style={{ animationDelay: `${Math.min(i, 24) * 15}ms` }}>
                    <button
                      type="button"
                      aria-current={s.symbol === sym ? 'true' : undefined}
                      onClick={() => navigate(`${APP}/decisions/${s.symbol}`)}
                      className={`relative flex w-full items-center justify-between gap-2 px-5 py-2 text-left ${s.symbol === sym ? 'bg-accent-soft/60 before:absolute before:inset-y-1.5 before:left-0 before:w-0.5 before:rounded-full before:bg-accent' : 'hover:bg-surface-2'}`}
                    >
                      <span className="min-w-0">
                        <span className="block text-[13px] font-medium">{s.symbol}</span>
                        {names[s.symbol] && <span className="block truncate text-[11px] text-text-faint">{names[s.symbol]}</span>}
                      </span>
                      <DecisionBadge decision={s.decision as Decision} />
                    </button>
                  </li>
                ))}
              </ul>
            )}
        </Card>
        <div className="min-w-0">{sym ? <Detail key={sym} symbol={sym} overrides={overrides} setOverrides={setOverrides} /> : signals.data && <Card><Empty>Select an asset.</Empty></Card>}</div>
      </div>
    </Page>
  )
}
