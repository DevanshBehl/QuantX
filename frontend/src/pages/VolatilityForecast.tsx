import { Link } from 'react-router-dom'

import { Badge } from '../components/ui/Badges'
import { Card } from '../components/ui/Card'
import { MetricGrid, MetricValue } from '../components/ui/Metric'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { Table, Td, Th, THead, Tr } from '../components/ui/Table'
import { useVolatility } from '../hooks/useApi'
import { pct, price } from '../lib/format'
import type { Volatility } from '../services/endpoints'
import { APP } from './registry'

type Forecast = Volatility['forecasts'][number]
type Horizon = Forecast['horizons'][number]

/** Forecast against the asset's own last year: a tenth either way counts as usual. */
function compared(h: Horizon, usual: number) {
  const ratio = h.volatility / usual
  return ratio > 1.1 ? 'wilder than usual' : ratio < 0.9 ? 'calmer than usual' : 'about usual'
}

const range = (h: Horizon) => `${price(h.range_low)} to ${price(h.range_high)}`

function Method({ h }: { h: Horizon }) {
  return h.method === 'formula'
    ? <Badge tone="info" title="The fitted formula beat every simple guess on data it had not seen.">FORMULA</Badge>
    : <Badge tone="neutral" title="The fitted formula did not pass its check for this group, so this is a weighted average of recent daily moves.">SIMPLE</Badge>
}

export function VolatilityForecast({ symbol }: { symbol: string }) {
  const query = useVolatility()
  const d = query.data
  const own = d?.forecasts.find((f) => f.symbol === symbol)
  const share = d ? `${Math.round(d.range_share * 10)} in 10` : ''
  return (
    <Card flush title="Volatility forecast" nature="model_estimate"
      description="How much prices are likely to move over the next 5 and 20 sessions. It does not say which way, and signals and position sizes do not use it.">
      {query.isError ? <div className="p-5"><ErrorState error={query.error} /></div>
        : !d ? <div className="p-5"><Skeleton className="h-48" /></div>
        : d.forecasts.length === 0 ? <Empty>No asset has the year of prices a forecast needs.</Empty>
        : (
          <>
            <div className="space-y-4 border-b border-border p-5">
              {own ? (
                <section aria-label={`Volatility forecast for ${symbol}`}>
                  <MetricGrid cols={4}>
                    {own.horizons.map((h) => <MetricValue key={h.sessions} label={`${symbol}, next ${h.sessions} sessions`} value={`${pct(h.volatility, 1)} a year`} hint={`${compared(h, own.usual_volatility)} (last year: ${pct(own.usual_volatility, 1)})`} />)}
                    {own.horizons.map((h) => <MetricValue key={`r${h.sessions}`} label={`Likely price after ${h.sessions} sessions (${own.currency})`} value={range(h)} hint={`Meant to hold ${share} outcomes, from ${price(own.close)} on ${own.as_of}`} />)}
                  </MetricGrid>
                </section>
              ) : <p className="text-[13px] text-text-muted">{symbol} has too little history for a forecast.</p>}
              <p role="note" className="text-xs leading-relaxed text-text-faint">
                FORMULA means the fitted formula beat every simple guess on later data (<span className="num">{d.checked_from}</span> to <span className="num">{d.checked_to}</span>). It did so
                for {d.checks.filter((c) => c.passed).map((c) => `${c.group}, ${c.sessions} sessions`).join('; ') || 'no group'}. Elsewhere it failed, so SIMPLE shows a weighted average of
                recent daily moves. On that data the price ranges held {pct(Math.min(...d.checks.map((c) => c.range_coverage)), 0)} to {pct(Math.max(...d.checks.map((c) => c.range_coverage)), 0)} of
                outcomes. Sudden news can move prices far outside them.
              </p>
            </div>
            <div className="max-h-[520px] overflow-auto">
              <Table minWidth={900} label="Volatility forecast for all assets and funds" scroll={false}>
                <THead sticky>
                  <Th first>Asset</Th>
                  <Th numeric>Last close</Th>
                  <Th numeric>Last year</Th>
                  {d.forecasts[0]!.horizons.map((h) => <Th key={h.sessions} numeric>Next {h.sessions} sessions</Th>)}
                  {d.forecasts[0]!.horizons.map((h) => <Th key={`r${h.sessions}`} numeric className="pr-5">Likely price, {h.sessions} sessions</Th>)}
                </THead>
                <tbody>
                  {d.forecasts.map((f) => (
                    <Tr key={f.symbol}>
                      <Td first>
                        <Link to={`${APP}/risk/${encodeURIComponent(f.symbol)}`} aria-current={f.symbol === symbol || undefined} className={`font-medium hover:text-accent ${f.symbol === symbol ? 'text-accent' : ''}`}>{f.symbol}</Link>
                        <span className="block text-[11px] text-text-faint">{f.group}</span>
                      </Td>
                      <Td numeric>
                        {price(f.close)} <span className="text-[11px] text-text-faint">{f.currency}</span>
                        <span className="block text-[10.5px] text-text-faint">{f.as_of}</span>
                      </Td>
                      <Td numeric>{pct(f.usual_volatility, 1)}</Td>
                      {f.horizons.map((h) => (
                        <Td key={h.sessions} numeric>
                          <span className="inline-flex items-center gap-1.5"><Method h={h} />{pct(h.volatility, 1)}</span>
                          <span className="block text-[10.5px] text-text-faint">{compared(h, f.usual_volatility)}</span>
                        </Td>
                      ))}
                      {f.horizons.map((h) => <Td key={`r${h.sessions}`} numeric className="pr-5">{range(h)}</Td>)}
                    </Tr>
                  ))}
                </tbody>
              </Table>
            </div>
          </>
        )}
    </Card>
  )
}
