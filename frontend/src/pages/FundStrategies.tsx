import { useMemo, useState } from 'react'

import { SeriesChart, type Row } from '../charts/SeriesChart'
import { Card } from '../components/ui/Card'
import { InlineField, Segmented } from '../components/ui/Controls'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { Table, Td, Th, THead, Tr } from '../components/ui/Table'
import { useFundBacktest, useFunds } from '../hooks/useApi'
import { money, num, pct, signClass } from '../lib/format'
import type { FundBacktest } from '../services/endpoints'
import { series as palette } from '../theme/tokens'

const RANGES = [
  { value: 'All', label: 'Since 2014', years: undefined },
  { value: '10Y', label: '10 years', years: 10 },
  { value: '5Y', label: '5 years', years: 5 },
  { value: '3Y', label: '3 years', years: 3 },
] as const
type Range = (typeof RANGES)[number]['value']
type Rule = FundBacktest['rules'][number]
const COLORS: Record<Rule['rule'], string> = { hold: palette.benchmark, sma200: palette.strategy, cross: palette.ema12 }

/** The gap in growth in words, decided by its interval and not by its sign alone. */
function verdict(r: Rule): { text: string; range?: string } {
  if (typeof r.gap !== 'number' || typeof r.gap_low !== 'number' || typeof r.gap_high !== 'number') return { text: 'The reference' }
  const range = `${pct(r.gap_low, 1, true)} to ${pct(r.gap_high, 1, true)} a year`
  if (r.gap_low > 0) return { text: 'Better than holding', range }
  if (r.gap_high < 0) return { text: 'Worse than holding', range }
  return { text: 'No clear difference', range }
}

/** Buy and hold against two moving-average rules on one index fund. No model is involved. */
export function FundStrategies() {
  const funds = useFunds()
  const [picked, setPicked] = useState('')
  const [range, setRange] = useState<Range>('All')
  const list = funds.data?.funds ?? []
  const symbol = picked || (list[0]?.symbol ?? '')
  const test = useFundBacktest(symbol, RANGES.find((r) => r.value === range)?.years)
  const d = test.data
  const data = useMemo<Row[]>(
    () => (d?.dates ?? []).map((date, i) => ({ date, ...Object.fromEntries(Object.entries(d!.equity).map(([k, v]) => [k, v[i] ?? null])) })),
    [d],
  )
  const currency = d?.currency ?? 'USD'
  return (
    <Card title="Index funds outside the US: simple strategies" nature="simulated"
      description="Would buying and keeping the fund have beaten moving in and out of it? No prediction model is used."
      actions={list.length > 0 && (
        <>
          <InlineField label="Fund">
            <select aria-label="Fund" value={symbol} onChange={(e) => setPicked(e.target.value)} className="h-8">
              {list.map((f) => <option key={f.symbol} value={f.symbol}>{f.symbol} · {f.follows}</option>)}
            </select>
          </InlineField>
          <Segmented label="Test period" options={RANGES} value={range} onChange={setRange} />
        </>
      )}>
      {funds.isError ? <ErrorState error={funds.error} />
        : funds.data && list.length === 0 ? <Empty>No fund data is stored yet. Run scripts/ingest.py --funds to download it.</Empty>
        : test.isError ? <ErrorState error={test.error} />
        : !d ? <Skeleton className="h-96" />
        : (
          <div className="space-y-4">
            <Table minWidth={860} label="Fund strategy results">
              <THead>
                <Th first>Rule</Th>
                <Th numeric>Final value</Th>
                <Th numeric>Total return</Th>
                <Th numeric>Per year</Th>
                <Th numeric>Deepest fall</Th>
                <Th numeric>Sharpe</Th>
                <Th numeric>Buys and sells</Th>
                <Th numeric>Days invested</Th>
                <Th title="Difference in yearly growth, with its 95% range">Against holding</Th>
              </THead>
              <tbody>
                {d.rules.map((r) => (
                  <Tr key={r.rule}>
                    <Td first className="font-medium">{r.label}</Td>
                    <Td numeric>{money(r.final_value, currency)}</Td>
                    <Td numeric className={signClass(r.total_return)}>{pct(r.total_return, 1, true)}</Td>
                    <Td numeric className={signClass(r.cagr)}>{pct(r.cagr, 1, true)}</Td>
                    <Td numeric>{pct(r.max_drawdown, 1)}</Td>
                    <Td numeric>{num(r.sharpe, 2)}</Td>
                    <Td numeric>{num(r.trades, 0)}</Td>
                    <Td numeric>{pct(r.invested, 0)}</Td>
                    <Td>
                      {verdict(r).text}
                      <span className="num block text-[10.5px] text-text-faint">{verdict(r).range}</span>
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
            <SeriesChart data={data} height={300} log format={(v) => money(v, currency)}
              series={d.rules.map((r) => ({ key: r.rule, label: r.label, color: COLORS[r.rule], dashed: r.rule === 'hold' }))}
              summary={`Portfolio value, log scale. ${money(d.initial_capital, currency)} on ${d.start}. On ${d.end}: ${d.rules.map((r) => `${r.label} ${money(r.final_value, currency)}`).join(', ')}.`} />
            <p className="text-xs leading-relaxed text-text-faint">
              Each rule is fully in the fund or fully in cash. It decides on one day's close and trades at the next day's close, paying {num(d.cost_bps / 100, 2)}% each
              way. Cash earns nothing, and taxes are not included: selling often can add tax. One past period says little about the next one.
              {!d.includes_dividends && <span className="text-warning"> Yahoo's prices for this fund leave out nearly all dividends, so every result here is too low, buy and hold most of all.</span>}
            </p>
          </div>
        )}
    </Card>
  )
}
