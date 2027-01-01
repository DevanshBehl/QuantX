import { useState } from 'react'
import { Link } from 'react-router-dom'

import { SeriesChart } from '../charts/SeriesChart'
import { Page } from '../components/layout/Page'
import { PageHeader } from '../components/layout/PageHeader'
import { Badge } from '../components/ui/Badges'
import { Card } from '../components/ui/Card'
import { Segmented } from '../components/ui/Controls'
import { MetricGrid, MetricValue } from '../components/ui/Metric'
import { ProbabilityBar } from '../components/ui/ProbabilityBar'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { Table, Td, Th, THead, Tr } from '../components/ui/Table'
import { useDiary } from '../hooks/useApi'
import { num, pct, price } from '../lib/format'
import type { Diary } from '../services/endpoints'
import { series } from '../theme/tokens'
import { APP } from './registry'

type Forecast = Diary['latest'][number]

const HORIZONS = [{ value: '5', label: '5 sessions' }, { value: '20', label: '20 sessions' }] as const
const LATE_AFTER = 36 * 3600 * 1000 // a daily run that is this old did not happen

const moment = (iso: string) =>
  new Date(iso).toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })

/** Forecasts saved before the outcome was known, and what happened next. */
export function ForecastDiary() {
  const query = useDiary()
  const d = query.data
  return (
    <Page>
      <PageHeader title="Forecast Diary" nature="model_estimate"
        subtitle="Every day the app's forecasts are saved before the next session opens, then compared with what happened 5 and 20 sessions later. A saved forecast is never changed, and a missed day is never filled in." />
      {query.isError ? <ErrorState error={query.error} />
        : !d ? <Skeleton className="h-64" />
        : !d.updated_at ? <Card title="Not started"><Empty>No forecast is saved yet. Run scripts/diary.py schedule to start the daily run.</Empty></Card>
        : <Started d={d} updated={d.updated_at} />}
    </Page>
  )
}

function Started({ d, updated }: { d: Diary; updated: string }) {
  const [now] = useState(() => Date.now())
  const stale = now - new Date(updated).getTime() > LATE_AFTER
  const notes = d.last_notes
  const problems = [
    stale && 'The last daily run is more than a day and a half old. Was the laptop on and online?',
    !d.intact && 'Some saved forecasts no longer match the fingerprint taken when they were saved, so do not trust these scores.',
    notes.not_updated.length > 0 && `New prices could not be downloaded for ${notes.not_updated.join(', ')}.`,
    ...notes.problems,
  ].filter((x): x is string => Boolean(x))
  return (
    <div className="space-y-4">
      <Card title="Record so far" description={<>First run {moment(d.started_at ?? updated)}. Last run {moment(updated)}.</>}>
        <MetricGrid cols={4}>
          <MetricValue label="Forecasts saved" value={num(d.saved, 0)} hint="One per asset, session and length (5 and 20 sessions)." />
          <MetricValue label="Scored" value={num(d.scored, 0)} hint="Forecasts whose 5 or 20 sessions have passed." />
          <MetricValue label="Missed" value={num(d.missed.length, 0)} hint="Asset sessions with no forecast made in time, for example because the laptop was off. They are never added later." />
          <MetricValue label="Record" value={d.intact ? 'Unchanged' : 'Changed'} hint="Each run stores a fingerprint of its forecasts. They are checked again on every run." />
        </MetricGrid>
        {problems.length > 0 && (
          <ul role="note" className="mt-5 space-y-1 border-t border-border pt-4 text-[13px] text-text-muted">
            {problems.map((p) => <li key={p}>{p}</li>)}
          </ul>
        )}
        <Days days={d.days} />
      </Card>
      <Ranges d={d} />
      <Direction d={d} />
      <Forecasts title="Newest forecasts" rows={d.latest} empty="No forecast is saved yet."
        description="The latest saved forecast for each asset, with the exact time it was made." />
      <Forecasts title="Latest results" rows={d.recent} results empty="The first 5-session results come about a week after the first forecast."
        description="What happened after the forecasts that came due most recently. Prices are on the scale of the forecast day." />
    </div>
  )
}

/** One square per session: full when every forecast was saved, hollow when none was. */
function Days({ days }: { days: Diary['days'] }) {
  if (days.length === 0) return null
  return (
    <div className="mt-5 border-t border-border pt-4">
      <ul aria-label="Sessions" className="flex flex-wrap gap-1">
        {days.map((x) => {
          const share = x.saved / Math.max(1, x.saved + x.missed)
          const text = `${x.date}: ${x.saved} saved, ${x.missed} missed`
          return <li key={x.date} aria-label={text} title={text} className="size-3.5 rounded-[3px] border border-white/40" style={{ background: `rgb(255 255 255 / ${share * 0.85})` }} />
        })}
      </ul>
      <p className="mt-2 text-xs text-text-faint">One square per session, oldest first. Solid: nothing missed. Hollow: all missed.</p>
    </div>
  )
}

function Ranges({ d }: { d: Diary }) {
  const target = pct(d.range_share, 0)
  return (
    <Card flush title="Price ranges and volatility" nature="model_estimate"
      description={`A good range holds about ${target} of prices: far fewer means it was too narrow, far more means too wide. Volatility error compares the fitted formula with a weighted average of recent days; lower is better.`}>
      {d.ranges.length === 0 ? <Empty>Nothing to score yet. The first 5-session results come about a week after the first forecast.</Empty> : (
        <>
          <Table minWidth={860} label="Range and volatility scores">
            <THead>
              <Th first>Group</Th><Th numeric>Sessions</Th><Th numeric>Scored</Th><Th numeric>Separate periods</Th>
              <Th numeric>Inside the range</Th><Th numeric>Simple range</Th><Th numeric>Formula error</Th><Th numeric className="pr-5">Simple error</Th>
            </THead>
            <tbody>
              {d.ranges.map((r) => (
                <Tr key={`${r.group}${r.sessions}`}>
                  <Td first>{r.group} <Badge tone={r.shown === 'formula' ? 'soft' : 'quiet'} title="Which of the two the app shows for this group">{r.shown.toUpperCase()}</Badge></Td>
                  <Td numeric>{r.sessions}</Td><Td numeric>{r.scored}</Td><Td numeric>{r.periods}</Td>
                  <Td numeric>{pct(r.inside, 0)}</Td><Td numeric>{pct(r.inside_simple, 0)}</Td>
                  <Td numeric>{num(r.volatility_error, 3)}</Td><Td numeric className="pr-5">{num(r.volatility_error_simple, 3)}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
          <div className="space-y-4 border-t border-border p-5">
            {d.course.length > 1 && (
              <SeriesChart height={200} domain={[0, 1]} format={(v) => pct(v, 0)}
                data={d.course.map((c) => ({ date: c.date, inside: c.inside, target: d.range_share }))}
                series={[{ key: 'inside', label: 'Inside the range so far', color: series.strategy }, { key: 'target', label: `Target ${target}`, color: series.benchmark, dashed: true }]}
                summary="Share of all 5-session prices so far that ended inside their range." />
            )}
            <p role="note" className="text-xs leading-relaxed text-text-faint">
              Read "separate periods" as the real amount of evidence. Forecasts made on neighbouring days share most of their sessions, and assets move together,
              so many scored forecasts can still be only a few independent tests.
            </p>
          </div>
        </>
      )}
    </Card>
  )
}

function Direction({ d }: { d: Diary }) {
  return (
    <Card flush title="Direction" nature="model_estimate"
      description="The model's up, sideways and down probabilities over 5 sessions, against always quoting how often each happened up to mid 2022. Lower error is better.">
      {d.direction.length === 0 ? <Empty>Nothing to score yet.</Empty> : (
        <>
          <Table minWidth={760} label="Direction scores">
            <THead>
              <Th first>Model</Th><Th numeric>Scored</Th><Th numeric>Separate periods</Th><Th numeric>Model error</Th>
              <Th numeric>Simple error</Th><Th numeric>Model right</Th><Th numeric className="pr-5">Simple right</Th>
            </THead>
            <tbody>
              {d.direction.map((r) => (
                <Tr key={r.model}>
                  <Td first>{r.model}</Td><Td numeric>{r.scored}</Td><Td numeric>{r.periods}</Td>
                  <Td numeric>{num(r.log_loss, 3)}</Td><Td numeric>{num(r.log_loss_simple, 3)}</Td>
                  <Td numeric>{pct(r.right, 0)}</Td><Td numeric className="pr-5">{pct(r.right_simple, 0)}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
          <p role="note" className="border-t border-border p-5 text-xs leading-relaxed text-text-faint">
            Neither direction model passed the reliability rule. A few months are too short to show that they work, whichever way these numbers fall.
          </p>
        </>
      )}
    </Card>
  )
}

function Forecasts({ title, description, rows, results = false, empty }: {
  title: string
  description: string
  rows: Forecast[]
  results?: boolean
  empty: string
}) {
  const [horizon, setHorizon] = useState<'5' | '20'>('5')
  const shown = rows.filter((r) => String(r.sessions) === horizon)
  return (
    <Card flush title={title} description={description} nature="model_estimate"
      actions={<Segmented label={`${title}: length`} options={HORIZONS} value={horizon} onChange={setHorizon} />}>
      {shown.length === 0 ? <Empty>{rows.length ? 'Nothing for this length yet.' : empty}</Empty> : (
        <div className="max-h-[520px] overflow-auto">
          <Table minWidth={900} label={title} scroll={false}>
            <THead sticky>
              <Th first>Asset</Th><Th>Made</Th><Th numeric>Price then</Th><Th numeric>Likely range</Th>
              {results && <Th numeric>Price after</Th>}
              {results && <Th>Result</Th>}
              {horizon === '5' && <Th className="pr-5">Direction</Th>}
            </THead>
            <tbody>
              {shown.map((f) => (
                <Tr key={`${f.symbol}${f.as_of}`}>
                  <Td first><Link to={`${APP}/risk/${encodeURIComponent(f.symbol)}`} className="font-medium hover:text-accent">{f.symbol}</Link></Td>
                  <Td className="num text-text-muted">{moment(f.made_at)}</Td>
                  <Td numeric>
                    {price(f.close)} <span className="text-[11px] text-text-faint">{f.currency}</span>
                    <span className="block text-[10.5px] text-text-faint">{f.as_of}</span>
                  </Td>
                  <Td numeric>{price(f.range_low)} to {price(f.range_high)}</Td>
                  {results && f.outcome && (
                    <>
                      <Td numeric>
                        {price(f.outcome.price)} <span className="text-[11px] text-text-faint">{pct(f.outcome.move, 1, true)}</span>
                        <span className="block text-[10.5px] text-text-faint">{f.outcome.date}</span>
                      </Td>
                      <Td>
                        <Badge tone={f.outcome.inside ? 'soft' : 'outline'}>{f.outcome.inside ? 'INSIDE' : 'OUTSIDE'}</Badge>
                        {f.outcome.direction && <span className="ml-2 text-text-muted">{f.outcome.direction.toLowerCase()}</span>}
                      </Td>
                    </>
                  )}
                  {horizon === '5' && <Td className="pr-5"><ProbabilityBar p={f.probabilities} compact /></Td>}
                </Tr>
              ))}
            </tbody>
          </Table>
        </div>
      )}
    </Card>
  )
}
