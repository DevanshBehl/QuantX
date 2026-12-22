import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'

import App from '../App'
import { pct, price, yearsBefore } from '../lib/format'

afterEach(() => vi.unstubAllGlobals())

const meta = { data_as_of: '2026-12-18', model_version: 'logreg-test', data_nature: 'model_estimate' }
const signal = (symbol: string, decision: string, up: number, c1: number | null, sas: number) => ({
  symbol, as_of: '2026-12-18', decision, probabilities: { up, down: (1 - up) / 2, sideways: (1 - up) / 2 },
  expected_return: 0.001, confidence: 0.4, entry_reference_price: 100, stop_loss: null, take_profit: null,
  position_size: null, risk_reward_ratio: null, manipulation_risk: { score: sas, category: sas >= 65 ? 'HIGH' : 'LOW' },
  reasons: [], explanation: `${decision} for ${symbol}`, is_model_reliable: false, in_sample: false,
  change_1d: c1, change_5d: 0.02, meta,
})
const SIGNALS = {
  signals: [signal('SPY', 'NO_TRADE', 0.4, 0.01, 10), signal('AAA', 'BUY', 0.6, -0.02, 70),
            signal('BBB', 'NO_TRADE', 0.3, null, 30)],
  counts: { BUY: 1, SELL: 0, HOLD: 0, NO_TRADE: 2 },
  meta,
}

function renderAt(path: string, routes: Record<string, unknown>) {
  vi.stubGlobal('fetch', vi.fn((url: string) => {
    const key = Object.keys(routes).find((k) => url.includes(k))
    return key
      ? Promise.resolve(new Response(JSON.stringify(routes[key]), { status: 200, headers: { 'Content-Type': 'application/json' } }))
      : Promise.reject(new TypeError('offline'))
  }))
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('Market Scanner', () => {
  it('lists every asset with its decision and warns that the model is unreliable', async () => {
    renderAt('/scanner', { '/signals': SIGNALS })
    const table = await screen.findByRole('table')
    expect(within(table).getAllByRole('row')).toHaveLength(4)
    expect(within(table).getByText('BUY')).toBeInTheDocument()
    expect(screen.getByText(/not passed the reliability rule/)).toBeInTheDocument()
    expect(within(table).getByRole('link', { name: 'AAA' })).toHaveAttribute('href', '/asset/AAA')
  })

  it('filters by decision and sorts by column', async () => {
    renderAt('/scanner', { '/signals': SIGNALS })
    await screen.findByRole('table')
    fireEvent.change(screen.getByLabelText('Decision'), { target: { value: 'BUY' } })
    expect(screen.getAllByRole('row')).toHaveLength(2)
    fireEvent.change(screen.getByLabelText('Decision'), { target: { value: '' } })
    fireEvent.click(screen.getByRole('button', { name: /Anomaly score/ }))  // descending first
    const first = screen.getAllByRole('row')[1]!
    expect(within(first).getByText('AAA')).toBeInTheDocument()
  })

  it('shows the API error instead of an empty table', async () => {
    renderAt('/scanner', {})
    expect(await screen.findByRole('alert')).toBeInTheDocument()
  })
})

describe('Asset Analysis', () => {
  it('renders the asset header and the data-quality panel', async () => {
    renderAt('/asset/spy', {
      '/assets': [{ symbol: 'SPY', name: 'S&P 500 ETF', asset_type: 'etf', bars: 3000, first_date: '2014-01-02', last_date: '2026-12-18' }],
      '/data/quality': { symbol: 'SPY', rows_stored: 3000, rejected: 0, duplicates: 0, gaps: 2, run_at: '2026-12-18T00:00:00', snapshot_sha256: 'db51056fabc' },
    })
    expect(await screen.findByText('SPY · S&P 500 ETF')).toBeInTheDocument()
    expect(await screen.findByText('db51056f')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '1Y' })).toHaveAttribute('aria-pressed', 'true')
  })
})

describe('format helpers', () => {
  it('formats and handles missing values', () => {
    expect(pct(0.0123, 2, true)).toBe('+1.23%')
    expect(pct(null)).toBe('–')
    expect(price(43210.5)).toBe('43,211')
    expect(price(0.12345)).toBe('0.1235')
    expect(yearsBefore('2026-12-18', 1)).toBe('2025-12-18')
  })
})
