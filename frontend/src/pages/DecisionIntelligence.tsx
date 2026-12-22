import { useCallback, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { PageHeader } from '../components/layout/PageHeader'
import { DecisionBadge, ReliabilityBadge, SASBadge, StatusBadge, type Decision } from '../components/ui/Badges'
import { Card } from '../components/ui/Card'
import { Icon } from '../components/ui/Icon'
import { MetricGrid, MetricValue } from '../components/ui/Metric'
import { PriceLadder } from '../components/ui/PriceLadder'
import { ProbabilityBar } from '../components/ui/ProbabilityBar'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { ThresholdDrawer } from '../components/ui/ThresholdDrawer'
import { type ThresholdOverrides, useSignal, useSignals } from '../hooks/useApi'
import { num, pct } from '../lib/format'
import { ABSTAIN_REASONS, DECISION_REASONS } from '../lib/glossary'
import type { Signal } from '../services/endpoints'
import { APP, assetPath } from './registry'

const HORIZON_DAYS = 5

interface Condition { label: string; value: string; rule: string; ok: boolean | null }

/**
 * The BUY conditions evaluated on the returned numbers and the thresholds the engine reports it
 * used, so a reader can see which gate stopped a trade. The engine's own reason codes remain
 * the authority; this table only lays the numbers side by side.
 */
function buyConditions(s: Signal): Condition[] {
  const t = s.thresholds_used
  const p = s.probabilities
  const sas = s.manipulation_risk.score
  const has = (v: number | null | undefined): v is number => v !== null && v !== undefined
  return [
    { label: 'Model reliable', value: s.is_model_reliable ? 'yes' : 'no', rule: 'passed the reliability rule', ok: s.is_model_reliable },
    { label: 'Prediction made', value: s.prediction_status === 'OK' ? 'yes' : 'abstained', rule: 'no abstention reason', ok: s.prediction_status === 'OK' },
    { label: 'Manipulation risk', value: has(sas) ? sas.toFixed(0) : 'n/a', rule: `SAS < ${t.sas_veto}`, ok: has(sas) ? sas < (t.sas_veto ?? 65) : null },
    { label: 'P(UP)', value: pct(p.up), rule: `≥ ${pct(t.theta_buy, 0)}`, ok: p.up >= (t.theta_buy ?? 1) },
    { label: 'P(UP) − P(DOWN)', value: pct(p.up - p.down), rule: `≥ ${pct(t.delta, 0)}`, ok: p.up - p.down >= (t.delta ?? 1) },
    { label: 'Expected net return', value: pct(s.expected_return_net, 2, true), rule: `≥ ${pct(t.rho_min, 1)}`, ok: has(s.expected_return_net) ? s.expected_return_net >= (t.rho_min ?? 1) : null },
    { label: 'Risk / reward', value: num(s.risk_reward, 2), rule: `≥ ${num(t.min_rr, 1)}`, ok: has(s.risk_reward) ? s.risk_reward >= (t.min_rr ?? 99) - 1e-9 : null },
  ]
}

function Rationale({ s }: { s: Signal }) {
  const noTrade = s.decision === 'NO_TRADE'
  return (
    <Card title="Decision rationale" description="Reason codes in the order the engine applied its rules.">
      {noTrade && (
        <div className="mb-3 flex gap-2 rounded-md border border-border-strong bg-surface-2 p-3 text-[13px]">
          <Icon name="pause" className="mt-0.5 size-4 text-text-muted" />
          <p>
            <span className="font-medium">The engine abstained.</span>{' '}
            <span className="text-text-muted">NO TRADE is a valid outcome: the conditions below were not strong or trustworthy enough to act on.</span>
          </p>
        </div>
      )}
      <ol className="space-y-2">
        {s.reasons.map((r, i) => (
          <li key={r} className="flex gap-3 text-[13px]">
            <span className="num w-4 text-right text-text-faint">{i + 1}</span>
            <span>
              <span className="num text-xs">{r}</span>
              <span className="block text-text-muted">{DECISION_REASONS[r] ?? r}</span>
            </span>
          </li>
        ))}
      </ol>
      {s.abstain_reasons.length > 0 && (
        <div className="mt-3 border-t border-border pt-3">
          <p className="eyebrow mb-1">Prediction abstention reasons</p>
          <ul className="space-y-1 text-xs text-text-muted">
            {s.abstain_reasons.map((r) => <li key={r}><span className="num text-text">{r}</span> · {ABSTAIN_REASONS[r] ?? r}</li>)}
          </ul>
        </div>
      )}
      <p className="mt-3 border-t border-border pt-3 text-[13px] leading-relaxed text-text-muted">{s.explanation}</p>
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
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <span className="text-lg font-semibold">{s.symbol}</span>
            <DecisionBadge decision={s.decision as Decision} />
            <ReliabilityBadge reliable={s.is_model_reliable} />
            {s.in_sample && <StatusBadge status="IN-SAMPLE" title="The model was fitted on this period; not a forecast." />}
          </div>
          <div className="flex items-center gap-3 text-xs">
            <button type="button" onClick={() => setDrawer(true)} aria-haspopup="dialog"
              className="rounded-[5px] border border-border px-2 py-1 text-text-muted hover:border-border-strong hover:text-text">
              Thresholds{exploring && ' (modified)'}
            </button>
            <Link to={assetPath(s.symbol)} className="text-accent hover:underline">Asset Research</Link>
            <Link to={`${APP}/predictions/${s.symbol}`} className="text-accent hover:underline">Predictive Research</Link>
            <Link to={`${APP}/surveillance/${s.symbol}`} className="text-accent hover:underline">Surveillance</Link>
          </div>
        </div>
        <p className="mt-2 text-xs text-text-faint">
          Decision after the close of <span className="num text-text-muted">{s.as_of}</span> · horizon {HORIZON_DAYS} trading days ·
          model <span className="num">{s.model_version}</span>
        </p>
        {exploring && (
          <div role="status" className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-md border border-info/40 bg-info/5 px-3 py-2 text-xs">
            <span className="text-text-muted">
              <span className="font-medium text-info">Exploring thresholds.</span> This decision uses{' '}
              {Object.entries(overrides).map(([k, v]) => `${k} = ${v}`).join(', ')} instead of the frozen values; the
              system's decision is <span className="font-medium text-text">{frozen.data.decision.replace('_', ' ')}</span>.
            </span>
            <button type="button" onClick={() => setOverrides({})} className="text-info hover:underline">Reset to frozen</button>
          </div>
        )}
      </Card>
      {drawer && <ThresholdDrawer frozen={frozen.data.thresholds_used} value={overrides} onApply={setOverrides} onClose={close} />}

      <div className="grid gap-4 2xl:grid-cols-2">
        <Rationale s={s} />
        <Card title="BUY conditions" nature="model_estimate" description="Each condition with the threshold the engine used. All must hold for a BUY.">
          <table className="w-full text-[13px]">
            <thead className="text-left text-[11px] text-text-faint">
              <tr className="border-b border-border">
                <th scope="col" className="py-1.5 font-medium">Condition</th>
                <th scope="col" className="py-1.5 text-right font-medium">Value</th>
                <th scope="col" className="py-1.5 pl-3 font-medium">Needs</th>
                <th scope="col" className="py-1.5 text-right font-medium">Result</th>
              </tr>
            </thead>
            <tbody>
              {conds.map((c) => (
                <tr key={c.label} className="border-b border-border/60">
                  <th scope="row" className="py-1.5 text-left font-normal text-text-muted">{c.label}</th>
                  <td className="num py-1.5 text-right">{c.value}</td>
                  <td className="num py-1.5 pl-3 text-xs text-text-faint">{c.rule}</td>
                  <td className={`py-1.5 text-right text-xs ${c.ok === null ? 'text-text-faint' : c.ok ? 'text-positive' : 'text-negative'}`}>
                    {c.ok === null ? 'n/a' : c.ok ? 'pass' : 'fail'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-[11px] text-text-faint">
            SELL mirrors these with P(DOWN) ≥ {pct(s.thresholds_used.theta_sell, 0)}. RSI guards (above 80 / below 20) also apply.
          </p>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Probabilities" nature="model_estimate">
          <ProbabilityBar p={s.probabilities} />
          <MetricGrid>
            <div className="col-span-2 mt-3" />
            <MetricValue label="Expected return (gross)" value={pct(s.expected_return_gross, 2, true)} hint="Probability-weighted mean of each class's historical return" />
            <MetricValue label="Expected return (net)" value={pct(s.expected_return_net, 2, true)} hint="After round-trip costs" />
            <MetricValue label="Round-trip costs" value={pct(s.costs_used.round_trip, 2)} hint={`${s.costs_used.commission_bps} bps commission + ${s.costs_used.slippage_bps} bps slippage per side`} />
          </MetricGrid>
        </Card>
        <Card title="Levels and size" nature="simulated" description={levelsNote}>
          <PriceLadder entry={s.entry_reference_price} stop={s.stop_loss ?? null} target={s.take_profit ?? null} />
          <div className="mt-4 border-t border-border pt-3">
            <MetricGrid>
              <MetricValue label="Risk / reward" value={num(s.risk_reward, 2)} />
              <MetricValue label="Position size" value={pct(s.position_size_pct, 1)} hint="Share of simulated equity" />
            </MetricGrid>
            <p className="mt-2 text-[11px] text-text-faint">A simulated entry fills at the next open; stop and target are reset around that fill.</p>
          </div>
        </Card>
        <Card title="Anomaly risk" nature="model_estimate">
          <SASBadge score={s.manipulation_risk.score} category={s.manipulation_risk.category} />
          <p className="mt-3 text-xs text-text-faint">
            SAS ≥ {s.thresholds_used.sas_veto} blocks trading; ≥ {s.thresholds_used.sas_caution} halves the size. An anomaly is not proof of manipulation.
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
  const list = useMemo(
    () => (signals.data?.signals ?? []).filter((s) => !filter || s.decision === filter).sort((a, b) => a.symbol.localeCompare(b.symbol)),
    [signals.data, filter],
  )
  const sym = symbol?.toUpperCase() ?? list[0]?.symbol
  const counts = signals.data?.counts

  return (
    <section className="space-y-4 p-5">
      <PageHeader
        title="Decision Intelligence"
        nature="model_estimate"
        subtitle="BUY, SELL, HOLD or NO TRADE for each asset, with every condition and reason behind it. Decisions are simulated; nothing is executed."
      >
        <label className="flex items-center gap-1.5 text-xs text-text-faint">
          Decision
          <select value={filter} onChange={(e) => setFilter(e.target.value as Decision | '')}>
            <option value="">All ({signals.data?.signals.length ?? 0})</option>
            {(['BUY', 'SELL', 'HOLD', 'NO_TRADE'] as const).map((d) => (
              <option key={d} value={d}>{d.replace('_', ' ')} ({counts?.[d] ?? 0})</option>
            ))}
          </select>
        </label>
      </PageHeader>

      <div className="grid items-start gap-4 lg:grid-cols-[260px_minmax(0,1fr)]">
        <Card title="Assets" description={signals.data ? `Signals as of ${signals.data.meta.data_as_of}` : undefined} flush>
          {signals.isError ? <div className="p-4"><ErrorState error={signals.error} /></div>
            : !signals.data ? <div className="p-4"><Skeleton className="h-96" /></div>
            : list.length === 0 ? <Empty>No assets with this decision.</Empty>
            : (
              <ul className="max-h-56 overflow-auto py-1 lg:max-h-[720px]" aria-label="Signals by asset">
                {list.map((s) => (
                  <li key={s.symbol}>
                    <button
                      type="button"
                      aria-current={s.symbol === sym ? 'true' : undefined}
                      onClick={() => navigate(`${APP}/decisions/${s.symbol}`)}
                      className={`flex w-full items-center justify-between gap-2 px-4 py-1.5 text-left text-[13px] ${s.symbol === sym ? 'bg-accent-soft/60' : 'hover:bg-surface-2'}`}
                    >
                      <span className="font-medium">{s.symbol}</span>
                      <DecisionBadge decision={s.decision as Decision} />
                    </button>
                  </li>
                ))}
              </ul>
            )}
        </Card>
        <div className="min-w-0">{sym ? <Detail symbol={sym} overrides={overrides} setOverrides={setOverrides} /> : signals.data && <Card><Empty>Select an asset.</Empty></Card>}</div>
      </div>
    </section>
  )
}
