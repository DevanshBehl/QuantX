import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { PriceChart } from '../charts/PriceChart'
import { SeriesChart, type Row } from '../charts/SeriesChart'
import { Page } from '../components/layout/Page'
import { PageHeader } from '../components/layout/PageHeader'
import { Card } from '../components/ui/Card'
import { Segmented, Toggle } from '../components/ui/Controls'
import { MetricGrid, MetricValue } from '../components/ui/Metric'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { SortTh, Table, Td, Th, Tr } from '../components/ui/Table'
import { useIndexComparison, useIndices, useOhlcv } from '../hooks/useApi'
import { num, pct, price, signClass, yearsBefore } from '../lib/format'
import type { IndexSummary } from '../services/endpoints'
import { indexPalette } from '../theme/tokens'
import { indexPath } from './registry'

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

/** Market indices for tracking: no model, anomaly score or decision is ever computed for them. */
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
        subtitle="How the major markets are doing. Indices are tracked for information only: an index cannot be bought, so there are no predictions, anomaly scores, decisions or backtests for them." />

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

      {all.length > 0 && <Comparison all={all} />}
      {selected ? <Detail key={selected.symbol} index={selected} />
        : symbol && indices.data && <Card title={symbol.toUpperCase()}><Empty>This index is not stored. Pick one from the table.</Empty></Card>}
    </Page>
  )
}

function Comparison({ all }: { all: IndexSummary[] }) {
  const [range, setRange] = useState<Range>('5Y')
  const [picked, setPicked] = useState<string[]>(() => {
    const some = all.filter((i) => DEFAULT_COMPARED.includes(i.symbol))
    return (some.length ? some : all.slice(0, 3)).map((i) => i.symbol)
  })
  const shown = all.filter((i) => picked.includes(i.symbol))
  const cmp = useIndexComparison(shown.map((i) => i.symbol), yearsOf(range) || undefined)
  const color = (s: string) => indexPalette[all.findIndex((i) => i.symbol === s) % indexPalette.length]!
  const data = useMemo<Row[]>(
    () => (cmp.data?.dates ?? []).map((date, n) => ({ date, ...Object.fromEntries(Object.entries(cmp.data!.series).map(([s, v]) => [s, v[n] ?? null])) })),
    [cmp.data],
  )
  const flip = (s: string) => setPicked((cur) => (cur.includes(s) ? cur.filter((x) => x !== s) : [...cur, s]))
  const last = (s: string) => cmp.data?.series[s]?.filter((v) => v !== null).at(-1)

  return (
    <Card title="Growth compared" nature="historical"
      description="Weekly closes, every index set to 100 on the same starting week. Local currencies, so exchange-rate moves are not included."
      actions={<Segmented label="Comparison range" options={RANGES} value={range} onChange={setRange} />}>
      <div role="group" aria-label="Indices to compare" className="mb-4 flex flex-wrap gap-1.5">
        {all.map((i) => <Toggle key={i.symbol} on={picked.includes(i.symbol)} onClick={() => flip(i.symbol)} swatch={color(i.symbol)}>{label(i)}</Toggle>)}
      </div>
      {shown.length === 0 ? <Empty>Pick at least one index to compare.</Empty>
        : cmp.isError ? <ErrorState error={cmp.error} />
        : !cmp.data ? <Skeleton className="h-72" />
        : (
          <SeriesChart data={data} height={300} format={(v) => num(v, 0)} yLabel="Start = 100"
            series={shown.map((i) => ({ key: i.symbol, label: label(i), color: color(i.symbol) }))}
            summary={`100 on ${cmp.data.base_date}. Now: ${shown.map((i) => `${label(i)} ${num(last(i.symbol), 0)}`).join(', ')}.`} />
        )}
    </Card>
  )
}

function Detail({ index: i }: { index: IndexSummary }) {
  const [range, setRange] = useState<Range>('1Y')
  const years = yearsOf(range)
  const bars = useOhlcv(i.symbol, years ? yearsBefore(i.last_date, years) : undefined)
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
        : <PriceChart bars={bars.data.bars} dates={NO_DATES} series={NO_SERIES} overlays={NO_OVERLAYS} panes={NO_PANES} height={380} />}
    </Card>
  )
}
