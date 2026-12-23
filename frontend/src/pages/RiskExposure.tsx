import { type FormEvent, useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'

import { SeriesChart } from '../charts/SeriesChart'
import { PageHeader } from '../components/layout/PageHeader'
import { Badge } from '../components/ui/Badges'
import { Card } from '../components/ui/Card'
import { Icon } from '../components/ui/Icon'
import { MetricGrid, MetricValue } from '../components/ui/Metric'
import { PriceLadder } from '../components/ui/PriceLadder'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { type RiskParams, useAssets, useIndicators, usePortfolio, useRisk } from '../hooks/useApi'
import { num, pct, price, signClass, yearsBefore } from '../lib/format'
import type { Portfolio } from '../services/endpoints'
import { colors } from '../theme/tokens'
import { APP } from './registry'

const RANGES = [{ label: '1Y', years: 1 }, { label: '3Y', years: 3 }, { label: '5Y', years: 5 }, { label: 'All', years: 0 }] as const
const LIMIT_TEXT: Record<string, string> = {
  MAX_POSITION: 'Position above the per-asset limit',
  MAX_GROSS: 'Gross exposure above the limit (no leverage)',
  MAX_POSITIONS: 'More open positions than allowed',
}

function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="block text-xs">
      <span className="text-text-muted">{label}</span>
      {children}
      {hint && <span className="mt-0.5 block text-[11px] text-text-faint">{hint}</span>}
    </label>
  )
}

function Sizing({ symbol }: { symbol: string }) {
  const [form, setForm] = useState({ equity: '100000', risk: '1', k_sl: '2', k_tp: '3' })
  const [params, setParams] = useState<RiskParams>({})
  const risk = useRisk(symbol, params)
  const r = risk.data
  const valid = Number(form.equity) > 0 && Number(form.risk) >= 0.1 && Number(form.risk) <= 5 && Number(form.k_sl) > 0 && Number(form.k_tp) > 0
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (valid) setParams({ equity: Number(form.equity), risk_per_trade: Number(form.risk) / 100, k_sl: Number(form.k_sl), k_tp: Number(form.k_tp) })
  }
  return (
    <Card title="Position sizing" nature="simulated" description="Fixed-fractional sizing on ATR stops for a hypothetical long entry at the last close.">
      <form onSubmit={submit} className="grid grid-cols-2 gap-3 sm:grid-cols-4" aria-label="Sizing inputs">
        <Field label="Equity ($)"><input type="number" min={1} step="any" value={form.equity} onChange={(e) => setForm({ ...form, equity: e.target.value })} className="num mt-1 w-full" /></Field>
        <Field label="Risk per trade (%)" hint="0.1 to 5"><input type="number" min={0.1} max={5} step="any" value={form.risk} onChange={(e) => setForm({ ...form, risk: e.target.value })} className="num mt-1 w-full" /></Field>
        <Field label="Stop (× ATR)"><input type="number" min={0.1} max={10} step="any" value={form.k_sl} onChange={(e) => setForm({ ...form, k_sl: e.target.value })} className="num mt-1 w-full" /></Field>
        <Field label="Target (× ATR)"><input type="number" min={0.1} max={20} step="any" value={form.k_tp} onChange={(e) => setForm({ ...form, k_tp: e.target.value })} className="num mt-1 w-full" /></Field>
        <div className="col-span-2 sm:col-span-4">
          <button type="submit" disabled={!valid} className="rounded-[5px] bg-accent px-3 py-1.5 text-xs font-medium text-bg hover:bg-accent/90 disabled:opacity-40">Calculate</button>
        </div>
      </form>
      <div className="mt-4 border-t border-border pt-4">
        {risk.isError ? <ErrorState error={risk.error} />
          : !r ? <Skeleton className="h-36" />
          : (
            <div className="grid gap-6 md:grid-cols-2">
              <PriceLadder entry={r.entry_ref} stop={r.stop_loss} target={r.take_profit} />
              <div>
                <MetricGrid>
                  <MetricValue label="Shares" value={num(r.shares, r.shares % 1 ? 4 : 0)} />
                  <MetricValue label="Position value" value={`$${num(r.position_value, 0)}`} />
                  <MetricValue label="Share of equity" value={pct(r.position_pct, 1)} hint="Capped at the per-asset limit" />
                  <MetricValue label="Amount at risk" value={`$${num(r.risk_amount, 0)}`} hint="Shares × (entry − stop)" tone="text-negative" />
                  <MetricValue label="Risk / reward" value={num(r.risk_reward, 2)} />
                  <MetricValue label="ATR (14)" value={price(r.atr)} />
                </MetricGrid>
                <p className="mt-3 text-[11px] leading-relaxed text-text-faint">{r.note}</p>
              </div>
            </div>
          )}
      </div>
    </Card>
  )
}

interface Row { symbol: string; quantity: string; entry: string }

function PortfolioPanel({ symbols }: { symbols: string[] }) {
  const [equity, setEquity] = useState('100000')
  const [rows, setRows] = useState<Row[]>([])
  const mutation = usePortfolio()
  const result: Portfolio | undefined = mutation.data
  const filled = rows.filter((r) => r.symbol && Number(r.quantity) > 0 && Number(r.entry) > 0)
  const duplicate = new Set(filled.map((r) => r.symbol)).size !== filled.length
  const update = (i: number, patch: Partial<Row>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)))
  const evaluate = (e: FormEvent) => {
    e.preventDefault()
    mutation.mutate({ equity: Number(equity), positions: filled.map((r) => ({ symbol: r.symbol, quantity: Number(r.quantity), entry_price: Number(r.entry) })) })
  }
  return (
    <Card title="Simulated portfolio" nature="simulated"
      description="Enter hypothetical holdings to see exposure, open risk and limit checks. This is not a brokerage account and nothing is stored.">
      <form onSubmit={evaluate} aria-label="Simulated positions">
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Account equity ($)"><input type="number" min={1} value={equity} onChange={(e) => setEquity(e.target.value)} className="num mt-1 w-36" /></Field>
          <button type="button" onClick={() => setRows([...rows, { symbol: '', quantity: '', entry: '' }])} disabled={rows.length >= 50}
            className="rounded-[5px] border border-border px-3 py-1.5 text-xs text-text-muted hover:text-text">Add position</button>
        </div>
        {rows.length === 0 ? <p className="mt-3 text-xs text-text-faint">No positions yet. Add one to start; an empty portfolio is all cash.</p> : (
          <table className="mt-3 w-full text-[13px]">
            <thead className="text-left text-[11px] text-text-faint">
              <tr><th scope="col" className="py-1 font-medium">Asset</th><th scope="col" className="py-1 font-medium">Quantity</th><th scope="col" className="py-1 font-medium">Entry price</th><th className="sr-only">Remove</th></tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i}>
                  <td className="py-1 pr-2">
                    <select aria-label={`Asset ${i + 1}`} value={r.symbol} onChange={(e) => update(i, { symbol: e.target.value })} className="w-full">
                      <option value="">Choose…</option>
                      {symbols.map((s) => <option key={s} value={s}>{s}</option>)}
                    </select>
                  </td>
                  <td className="py-1 pr-2"><input aria-label={`Quantity ${i + 1}`} type="number" min={0} step="any" value={r.quantity} onChange={(e) => update(i, { quantity: e.target.value })} className="num w-full" /></td>
                  <td className="py-1 pr-2"><input aria-label={`Entry price ${i + 1}`} type="number" min={0} step="any" value={r.entry} onChange={(e) => update(i, { entry: e.target.value })} className="num w-full" /></td>
                  <td className="py-1 text-right">
                    <button type="button" onClick={() => setRows(rows.filter((_, j) => j !== i))} aria-label={`Remove position ${i + 1}`} className="text-text-faint hover:text-negative"><Icon name="cross" /></button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {duplicate && <p className="mt-2 text-xs text-negative">Each asset may appear only once.</p>}
        <button type="submit" disabled={duplicate || !(Number(equity) > 0) || mutation.isPending}
          className="mt-3 rounded-[5px] bg-accent px-3 py-1.5 text-xs font-medium text-bg hover:bg-accent/90 disabled:opacity-40">
          {mutation.isPending ? 'Evaluating…' : 'Evaluate portfolio'}
        </button>
      </form>

      {mutation.isError && <div className="mt-4"><ErrorState error={mutation.error} /></div>}
      {result && (
        <div className="mt-4 space-y-4 border-t border-border pt-4">
          <MetricGrid cols={4}>
            <MetricValue label="Open positions" value={String(result.exposure_by_asset.length)} hint="Simulated holdings in this portfolio" />
            <MetricValue label="Market value" value={`$${num(result.market_value, 0)}`} />
            <MetricValue label="Gross exposure" value={pct(result.gross_exposure, 1)} />
            <MetricValue label="Cash" value={`${pct(result.cash_pct, 1)}`} hint={`$${num(result.cash, 0)}`} />
            <MetricValue label="Open risk to stops" value={`$${num(result.open_risk, 0)}`} tone="text-negative" />
            <MetricValue label="Volatility (60d, ann.)" value={pct(result.portfolio_vol, 1)} />
            <MetricValue label="Drawdown now / 1y max" value={`${pct(result.current_drawdown, 1)} / ${pct(result.max_drawdown_1y, 1)}`} hint="Today's holdings replayed over the last year (hypothetical)" />
          </MetricGrid>
          {result.exposure_by_asset.length > 0 && (
            <ul className="space-y-1.5" aria-label="Exposure by asset">
              {result.exposure_by_asset.map((x) => {
                const w = Number(x.weight)
                return (
                  <li key={String(x.symbol)} className="grid grid-cols-[80px_1fr_56px_96px] items-center gap-2 text-xs">
                    <span className="font-medium">{String(x.symbol)}</span>
                    <span className="h-2 rounded-sm bg-surface-2" aria-hidden="true"><span className="block h-full rounded-sm bg-info/70" style={{ width: `${Math.min(w, 1) * 100}%` }} /></span>
                    <span className="num text-right">{pct(w, 1)}</span>
                    <span className={`num text-right ${signClass(Number(x.unrealized_pnl))}`}>{Number(x.unrealized_pnl) >= 0 ? '+' : '−'}${num(Math.abs(Number(x.unrealized_pnl)), 0)}</span>
                  </li>
                )
              })}
            </ul>
          )}
          {result.limit_breaches.length === 0
            ? <p className="flex items-center gap-1.5 text-xs text-positive"><Icon name="check" className="size-3.5" />All position, gross-exposure and count limits are respected.</p>
            : (
              <ul className="space-y-1">
                {result.limit_breaches.map((b, i) => (
                  <li key={i} className="flex flex-wrap items-center gap-2 text-xs">
                    <Badge tone="negative" icon="alert">LIMIT</Badge>
                    <span>{LIMIT_TEXT[String(b.limit)] ?? String(b.limit)}{b.symbol ? ` (${String(b.symbol)})` : ''}:</span>
                    <span className="num">{typeof b.value === 'number' && b.value <= 1 ? pct(b.value, 1) : String(b.value)} vs max {typeof b.max === 'number' && b.max <= 1 ? pct(b.max, 0) : String(b.max)}</span>
                  </li>
                ))}
              </ul>
            )}
        </div>
      )}
    </Card>
  )
}

export function RiskExposure() {
  const { symbol = 'SPY' } = useParams()
  const sym = symbol.toUpperCase()
  const navigate = useNavigate()
  const [range, setRange] = useState<(typeof RANGES)[number]['label']>('3Y')
  const assets = useAssets()
  const asset = assets.data?.find((a) => a.symbol === sym)
  const years = RANGES.find((r) => r.label === range)?.years ?? 3
  const start = asset?.last_date && years ? yearsBefore(asset.last_date, years) : undefined
  const ind = useIndicators(sym, start, undefined, 'hv,atr,drawdown')
  const rows = useMemo(() => {
    const s = ind.data?.series
    if (!s) return []
    const d = s.date as string[]
    return d.map((date, i) => ({
      date,
      hv_20: (s.hv_20 as (number | null)[])[i] ?? null,
      hv_60: (s.hv_60 as (number | null)[])[i] ?? null,
      atr: (s.atr_14 as (number | null)[])[i] ?? null,
      dd: (s.drawdown as (number | null)[])[i] ?? null,
    }))
  }, [ind.data])
  const crypto = asset?.asset_type === 'crypto'
  const worst = rows.reduce<number | null>((m, r) => (r.dd !== null && (m === null || r.dd < m) ? r.dd : m), null)
  const last = rows.at(-1)

  return (
    <section className="space-y-4 p-5">
      <PageHeader title="Risk & Exposure" nature="simulated"
        subtitle="Model-independent risk: volatility, ATR stops and targets, position sizing, drawdowns and a simulated portfolio's exposure.">
        <label className="flex items-center gap-1.5 text-xs text-text-faint">
          Asset
          <select value={sym} onChange={(e) => navigate(`${APP}/risk/${e.target.value}`)}>
            {(assets.data ?? [{ symbol: sym }]).map((a) => <option key={a.symbol} value={a.symbol}>{a.symbol}</option>)}
          </select>
        </label>
        <div role="group" aria-label="History range" className="flex gap-1">
          {RANGES.map((r) => (
            <button key={r.label} type="button" aria-pressed={range === r.label} onClick={() => setRange(r.label)}
              className={`rounded-[5px] border px-2 py-0.5 text-xs ${range === r.label ? 'border-accent text-accent' : 'border-border text-text-muted hover:text-text'}`}>{r.label}</button>
          ))}
        </div>
      </PageHeader>

      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
        <Sizing key={sym} symbol={sym} />
        <Card title="Assumptions" description="How these numbers are computed.">
          <ul className="space-y-2 text-xs leading-relaxed text-text-muted">
            <li><span className="text-text">Volatility</span> is the standard deviation of daily log returns, annualized with √{crypto ? '365 (crypto trades every day)' : '252 trading days'}.</li>
            <li><span className="text-text">ATR (14)</span> is the 14-day average true range, in price units.</li>
            <li><span className="text-text">Stop</span> = entry − k × ATR and <span className="text-text">target</span> = entry + k × ATR; long positions only.</li>
            <li><span className="text-text">Size</span> = equity × risk per trade ÷ (entry − stop), capped by the per-asset limit and rounded down {crypto ? '(fractional units for crypto)' : '(whole shares)'}.</li>
            <li><span className="text-text">Drawdown</span> is the fall from the highest close since the first stored bar.</li>
            <li>Gaps can jump past a stop: a simulated exit then fills at the next open, which can be worse.</li>
          </ul>
        </Card>
      </div>

      {ind.isError ? <ErrorState error={ind.error} /> : !ind.data ? <Skeleton className="h-64" /> : rows.length === 0 ? <Card><Empty>No history in this range.</Empty></Card> : (
        <div className="grid gap-4 xl:grid-cols-3">
          <Card title="Volatility" nature="historical" description={`Annualized, 20- and 60-day windows (√${crypto ? 365 : 252}).`}>
            <SeriesChart data={rows} format={(v) => pct(v, 0)} domain={[0, 'auto']}
              series={[{ key: 'hv_20', label: '20-day', color: colors.warning }, { key: 'hv_60', label: '60-day', color: colors.info }]}
              summary={`Latest 20-day ${pct(last?.hv_20, 1)}, 60-day ${pct(last?.hv_60, 1)}.`} />
          </Card>
          <Card title="ATR (14)" nature="historical" description="Average true range in price units: the stop and target distance unit.">
            <SeriesChart data={rows} format={(v) => price(v)} domain={[0, 'auto']}
              series={[{ key: 'atr', label: 'ATR (14)', color: colors.neutral }]}
              summary={`Latest ATR ${price(last?.atr)}.`} />
          </Card>
          <Card title="Drawdown" nature="historical" description="Fall from the running highest close.">
            <SeriesChart data={rows} format={(v) => pct(v, 0)} domain={['auto', 0]}
              series={[{ key: 'dd', label: 'Drawdown', color: colors.negative, kind: 'area' }]}
              summary={`Now ${pct(last?.dd, 1)}; deepest in range ${pct(worst, 1)}.`} />
          </Card>
        </div>
      )}

      <PortfolioPanel symbols={(assets.data ?? []).map((a) => a.symbol)} />
    </section>
  )
}
