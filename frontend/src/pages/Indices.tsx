import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { PriceChart, type Marker } from '../charts/PriceChart'
import { SeriesChart, type Row } from '../charts/SeriesChart'
import { Page } from '../components/layout/Page'
import { PageHeader } from '../components/layout/PageHeader'
import { Badge } from '../components/ui/Badges'
import { Card } from '../components/ui/Card'
import { InlineField, Segmented, Toggle } from '../components/ui/Controls'
import { ProbabilityBar } from '../components/ui/ProbabilityBar'
import { MetricGrid, MetricValue } from '../components/ui/Metric'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { SortTh, Table, Td, Th, THead, Tr } from '../components/ui/Table'
import { useCurrencies, useFunds, useIndexAlerts, useIndexComparison, useIndices, useOhlcv } from '../hooks/useApi'
import { num, pct, price, signClass, yearsBefore } from '../lib/format'
import { INDEX_MOVES, TERMS } from '../lib/glossary'
import type { IndexSummary } from '../services/endpoints'
import { indexPalette } from '../theme/tokens'
import { APP, indexPath } from './registry'

const RANGES = [
  { value: '1Y', label: '1 year', years: 1 },
  { value: '5Y', label: '5 years', years: 5 },
  { value: '10Y', label: '10 years', years: 10 },
  { value: 'All', label: 'All', years: 0 },
] as const
type Range = (typeof RANGES)[number]['value']
const yearsOf = (r: Range) => RANGES.find((x) => x.value === r)!.years

const COLUMNS = [
  { key: 'change_1d', label: '1 day' },
  { key: 'change_1m', label: '1 month' },
  { key: 'change_1y', label: '1 year' },
  { key: 'change_5y', label: '5 years' },
  { key: 'hv_20', label: 'Volatility', title: 'Annualized volatility of the last 20 daily returns' },
  { key: 'from_high_1y', label: 'Below 1y high', title: 'Last close against the highest close of the past year' },
] as const
type SortKey = (typeof COLUMNS)[number]['key']

const NO_DATES: string[] = []
const NO_SERIES = {}
const NO_OVERLAYS: [] = []
const NO_PANES = { rsi: false, macd: false }
const DEFAULT_COMPARED = ['^NSEI', '^NDX', '^GSPC']

const label = (i: IndexSummary) => i.name ?? i.symbol

/** Market indices for tracking: levels, growth and unusual moves. Never modelled or traded. */
export function Indices() {
  const { symbol } = useParams()
  const navigate = useNavigate()
  const indices = useIndices()
  const all = useMemo(() => indices.data?.indices ?? [], [indices.data])
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean } | null>(null) // null: config order
  const rows = useMemo(() => {
    if (!sort) return all
    return [...all].sort((a, b) => {
      const x = a[sort.key], y = b[sort.key]
      if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1 // missing sorts last
      return sort.desc ? y - x : x - y
    })
  }, [all, sort])
  const selected = symbol ? all.find((i) => i.symbol === symbol.toUpperCase()) : all[0]
  const missing = indices.data?.missing ?? []

  return (
    <Page>
      <PageHeader title="Market Indices" nature="historical"
        subtitle="How the major markets are doing. Indices are tracked for information only: an index cannot be bought, so there are no predictions, decisions or backtests for them. Funds that follow an index are listed separately below." />

      {missing.length > 0 && !indices.isPending && (
        <p role="note" className="rounded-lg border border-border bg-surface px-4 py-3 text-[13px] text-text-muted">
          No data yet for <span className="num text-text">{missing.join(', ')}</span>. Run <code className="num text-text">scripts/ingest.py --indices</code> to download it.
        </p>
      )}

      <Card flush title="All indices" nature="historical"
        description="Price changes in each index's own currency, as of its own last session. Most indices exclude dividends. Select a row to see its chart.">
        {indices.isError ? <div className="p-5"><ErrorState error={indices.error} /></div>
          : !indices.data ? <div className="p-5"><Skeleton className="h-64" /></div>
          : all.length === 0 ? <Empty>No index data is stored yet.</Empty>
          : (
            <Table minWidth={920} label="Market indices">
              <thead className="text-left text-[11px] font-medium uppercase tracking-wide text-text-faint">
                <tr className="border-b border-border">
                  <Th first>Index</Th>
                  <Th numeric>Last close</Th>
                  {COLUMNS.map((c) => (
                    <SortTh key={c.key} numeric label={c.label} title={'title' in c ? c.title : undefined}
                      active={sort?.key === c.key} desc={sort?.desc ?? true}
                      onClick={() => setSort((s) => ({ key: c.key, desc: s?.key === c.key ? !s.desc : true }))} />
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((i, n) => (
                  <Tr key={i.symbol} index={n} selected={i.symbol === selected?.symbol} onClick={() => navigate(indexPath(i.symbol))}>
                    <Td first>
                      <Link to={indexPath(i.symbol)} className="font-medium hover:text-accent" onClick={(e) => e.stopPropagation()}>{label(i)}</Link>
                      <span className="block text-[11px] text-text-faint">{i.symbol}{i.currency ? ` · ${i.currency}` : ''}</span>
                    </Td>
                    <Td numeric>
                      {price(i.last_close)}
                      <span className="block text-[10.5px] text-text-faint">{i.last_date}</span>
                    </Td>
                    {COLUMNS.map((c) => (
                      <Td key={c.key} numeric className={c.key === 'hv_20' ? '' : signClass(i[c.key])}>
                        {pct(i[c.key], c.key === 'change_1d' ? 2 : 1, c.key !== 'hv_20')}
                      </Td>
                    ))}
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}
      </Card>

      {all.length > 0 && <UnusualMoves />}
      {all.length > 0 && <Comparison all={all} />}
      <GlobalFunds />
      {selected ? <Detail key={selected.symbol} index={selected} />
        : symbol && indices.data && <Card title={symbol.toUpperCase()}><Empty>This index is not stored. Pick one from the table.</Empty></Card>}
    </Page>
  )
}

/** Funds listed outside the US that follow an index, with the experimental model's estimates. */
function GlobalFunds() {
  const funds = useFunds()
  const d = funds.data
  const m = d?.model
  return (
    <Card flush title="Index funds outside the US" nature="model_estimate"
      description="Funds you can buy that follow an index, with an experimental estimate of the next 5 sessions. Prices are in each fund's own currency and include dividends unless marked.">
      {funds.isError ? <div className="p-5"><ErrorState error={funds.error} /></div>
        : !d ? <div className="p-5"><Skeleton className="h-48" /></div>
        : d.funds.length === 0 ? <Empty>No fund data is stored yet. Run scripts/ingest.py --funds to download it.</Empty>
        : (
          <>
            <p role="note" className="border-b border-border px-5 py-3 text-[13px] leading-relaxed text-text-muted">
              {m ? (
                <>
                  <Badge tone={m.is_reliable ? 'info' : 'warning'} icon={m.is_reliable ? undefined : 'alert'}>{m.is_reliable ? 'EXPERIMENT' : 'NOT RELIABLE'}</Badge>{' '}
                  {m.is_reliable ? 'This separate model passed the reliability rule. '
                    : 'This separate model failed the reliability rule, so do not act on these estimates. '}
                  Against always quoting the usual shares of up, sideways and down, its error was {pct(Math.abs(m.cv_skill), 1)} {m.cv_skill >= 0 ? 'lower' : 'higher'} in
                  cross-validation and {pct(Math.abs(m.holdout_skill), 1)} {m.holdout_skill >= 0 ? 'lower' : 'higher'} on later data
                  (<span className="num">{m.holdout_start}</span> to <span className="num">{m.holdout_end}</span>).
                </>
              ) : d.note}
            </p>
            <Table minWidth={900} label="Index funds outside the US">
              <THead>
                <Th first>Fund</Th>
                <Th>Follows</Th>
                <Th numeric>Last close</Th>
                <Th numeric>1 day</Th>
                <Th numeric>1 month</Th>
                <Th numeric>1 year</Th>
                <Th className="pr-5">Estimate, next 5 sessions</Th>
              </THead>
              <tbody>
                {d.funds.map((f, n) => (
                  <Tr key={f.symbol} index={n}>
                    <Td first>
                      <Link to={`${APP}/risk/${encodeURIComponent(f.symbol)}`} title="Risk and position sizing" className="font-medium hover:text-accent">{f.symbol}</Link>
                      <span className="block max-w-56 truncate text-[11px] text-text-faint">{f.name}</span>
                      {!f.includes_dividends && <span className="block text-[10.5px] text-warning">Dividends not included</span>}
                    </Td>
                    <Td>{f.follows}</Td>
                    <Td numeric>
                      {price(f.last_close)} <span className="text-[11px] text-text-faint">{f.currency}</span>
                      <span className="block text-[10.5px] text-text-faint">{f.last_date}</span>
                    </Td>
                    <Td numeric className={signClass(f.change_1d)}>{pct(f.change_1d, 2, true)}</Td>
                    <Td numeric className={signClass(f.change_1m)}>{pct(f.change_1m, 1, true)}</Td>
                    <Td numeric className={signClass(f.change_1y)}>{pct(f.change_1y, 1, true)}</Td>
                    <Td className="pr-5">
                      <ProbabilityBar p={f.estimate?.probabilities} compact />
                      {f.estimate && f.estimate.as_of !== f.last_date && <span className="block text-[10.5px] text-text-faint">from {f.estimate.as_of}: US data is older than this fund's</span>}
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          </>
        )}
    </Card>
  )
}

const PERIODS = [
  { value: '90', label: '90 days' },
  { value: '365', label: '1 year' },
  { value: '1825', label: '5 years' },
  { value: '36500', label: 'All' },
] as const

function LevelBadge({ level }: { level: 'UNUSUAL' | 'EXTREME' }) {
  return level === 'EXTREME'
    ? <Badge tone="negative" icon="alert" title="Rarer than 1 day in 1,000 in the reference period">EXTREME</Badge>
    : <Badge tone="warning" title="Rarer than 1 day in 100 in the reference period">UNUSUAL</Badge>
}

/** Price-only alerts, newest first. Neighbouring days are one alert, dated at the most extreme. */
function UnusualMoves() {
  const navigate = useNavigate()
  const [period, setPeriod] = useState<(typeof PERIODS)[number]['value']>('365')
  const [level, setLevel] = useState<'unusual' | 'extreme'>('unusual')
  const moves = useIndexAlerts({ min_level: level, lookback_days: Number(period) })
  const rows = moves.data?.alerts ?? []
  return (
    <Card flush title="Unusual moves" info={TERMS.indexMoves} nature="model_estimate"
      description="Moves that were rare compared with the index's own recent sessions, from prices only. They show that something happened, not why, and they do not predict what comes next."
      actions={
        <>
          <InlineField label="Level">
            <select aria-label="Level" value={level} onChange={(e) => setLevel(e.target.value as 'unusual' | 'extreme')} className="h-8">
              <option value="unusual">Unusual and extreme</option>
              <option value="extreme">Extreme only</option>
            </select>
          </InlineField>
          <Segmented label="Alert period" options={PERIODS} value={period} onChange={setPeriod} />
        </>
      }>
      {moves.isError ? <div className="p-5"><ErrorState error={moves.error} /></div>
        : !moves.data ? <div className="p-5"><Skeleton className="h-40" /></div>
        : rows.length === 0 ? <Empty>No unusual moves in this period.</Empty>
        : (
          <div className="max-h-[420px] overflow-auto">
            <Table minWidth={760} label="Unusual index moves">
              <THead sticky>
                <Th first>Date</Th>
                <Th>Index</Th>
                <Th>Level</Th>
                <Th className="pr-5">What happened</Th>
              </THead>
              <tbody>
                {rows.map((a) => (
                  <Tr key={`${a.symbol}|${a.date}`} onClick={() => navigate(indexPath(a.symbol))}>
                    <Td first className="num align-top">{a.date}</Td>
                    <Td className="align-top">
                      <Link to={indexPath(a.symbol)} className="font-medium hover:text-accent" onClick={(e) => e.stopPropagation()}>{a.name ?? a.symbol}</Link>
                    </Td>
                    <Td className="align-top"><LevelBadge level={a.level} /></Td>
                    <Td className="whitespace-normal pr-5">
                      <span className="font-medium">{INDEX_MOVES[a.kind]}</span>
                      <span className="block text-xs text-text-muted">{a.explanation}</span>
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          </div>
        )}
    </Card>
  )
}

function Comparison({ all }: { all: IndexSummary[] }) {
  const [range, setRange] = useState<Range>('5Y')
  const [picked, setPicked] = useState<string[]>(() => {
    const some = all.filter((i) => DEFAULT_COMPARED.includes(i.symbol))
    return (some.length ? some : all.slice(0, 3)).map((i) => i.symbol)
  })
  const shown = all.filter((i) => picked.includes(i.symbol))
  const [currency, setCurrency] = useState('') // empty: each index in its own
  const currencies = useCurrencies()
  const cmp = useIndexComparison(shown.map((i) => i.symbol), yearsOf(range) || undefined, currency || undefined)
  const color = (s: string) => indexPalette[all.findIndex((i) => i.symbol === s) % indexPalette.length]!
  const data = useMemo<Row[]>(
    () => (cmp.data?.dates ?? []).map((date, n) => ({ date, ...Object.fromEntries(Object.entries(cmp.data!.series).map(([s, v]) => [s, v[n] ?? null])) })),
    [cmp.data],
  )
  const flip = (s: string) => setPicked((cur) => (cur.includes(s) ? cur.filter((x) => x !== s) : [...cur, s]))
  const last = (s: string) => cmp.data?.series[s]?.filter((v) => v !== null).at(-1)

  return (
    <Card title="Growth compared" nature="historical"
      description={`Weekly closes, every index set to 100 on the same starting week. ${currency ? `Converted to ${currency} at each day's rate, so exchange-rate moves are included.` : 'Local currencies, so exchange-rate moves are not included.'}`}
      actions={
        <>
          <InlineField label="Currency">
            <select aria-label="Comparison currency" value={currency} onChange={(e) => setCurrency(e.target.value)} className="h-8">
              <option value="">Each index's own</option>
              {(currencies.data?.currencies ?? []).map((c) => <option key={c.code} value={c.code}>{c.code}</option>)}
            </select>
          </InlineField>
          <Segmented label="Comparison range" options={RANGES} value={range} onChange={setRange} />
        </>
      }>
      <div role="group" aria-label="Indices to compare" className="mb-4 flex flex-wrap gap-1.5">
        {all.map((i) => <Toggle key={i.symbol} on={picked.includes(i.symbol)} onClick={() => flip(i.symbol)} swatch={color(i.symbol)}>{label(i)}</Toggle>)}
      </div>
      {shown.length === 0 ? <Empty>Pick at least one index to compare.</Empty>
        : cmp.isError ? <ErrorState error={cmp.error} />
        : !cmp.data ? <Skeleton className="h-72" />
        : (
          <SeriesChart data={data} height={300} format={(v) => num(v, 0)} yLabel="Start = 100"
            series={shown.map((i) => ({ key: i.symbol, label: label(i), color: color(i.symbol) }))}
            summary={`100 on ${cmp.data.base_date}${cmp.data.currency ? `, in ${cmp.data.currency}` : ''}. Now: ${shown.map((i) => `${label(i)} ${num(last(i.symbol), 0)}`).join(', ')}.`} />
        )}
    </Card>
  )
}

function Detail({ index: i }: { index: IndexSummary }) {
  const [range, setRange] = useState<Range>('1Y')
  const years = yearsOf(range)
  const bars = useOhlcv(i.symbol, years ? yearsBefore(i.last_date, years) : undefined)
  const alerts = useIndexAlerts({ symbol: i.symbol, lookback_days: 36_500 })
  const markers = useMemo<Marker[]>(() => {
    const first = bars.data?.bars[0]?.date
    if (!first) return []
    return (alerts.data?.alerts ?? []).filter((a) => a.date >= first) // none before the first bar shown
      .map((a) => ({ date: a.date, label: INDEX_MOVES[a.kind], severe: a.level === 'EXTREME' }))
  }, [alerts.data, bars.data])
  return (
    <Card title={`${label(i)} (${i.symbol})`} nature="historical"
      description={<>Daily bars from <span className="num">{i.first_date}</span> to <span className="num">{i.last_date}</span>{i.currency ? `, in ${i.currency}` : ''}. Index volume can be missing on older days.</>}
      actions={<Segmented label="Chart range" options={RANGES} value={range} onChange={setRange} />}>
      <div className="mb-5">
        <MetricGrid cols={4}>
          <MetricValue label="Last close" value={price(i.last_close)} />
          <MetricValue label="Highest close, 1 year" value={price(i.high_1y)} />
          <MetricValue label="Lowest close, 1 year" value={price(i.low_1y)} />
          <MetricValue label="Largest fall, 1 year" value={pct(i.max_drawdown_1y, 1)} hint="The biggest drop from a high to a later low, on closing prices" />
        </MetricGrid>
      </div>
      {bars.isError ? <ErrorState error={bars.error} />
        : !bars.data ? <Skeleton className="h-96" />
        : bars.data.bars.length === 0 ? <Empty>No bars in this range.</Empty>
        : <PriceChart bars={bars.data.bars} dates={NO_DATES} series={NO_SERIES} overlays={NO_OVERLAYS} panes={NO_PANES} markers={markers} alertLabel="Unusual move (red: extreme)" height={380} />}
    </Card>
  )
}
