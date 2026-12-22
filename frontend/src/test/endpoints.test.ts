import { afterEach, describe, expect, it, vi } from 'vitest'

import { api, qs } from '../services/endpoints'

afterEach(() => vi.unstubAllGlobals())

function capture() {
  const fetchMock = vi.fn().mockResolvedValue(new Response('{}', { status: 200 }))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

describe('endpoints', () => {
  it('builds query strings from defined values only', () => {
    expect(qs({ a: 1, b: undefined, c: null, d: '', e: 'x' })).toBe('?a=1&e=x')
    expect(qs()).toBe('')
  })

  it('upper-cases and encodes symbols', async () => {
    const f = capture()
    await api.ohlcv(' btc-usd ', { limit: 10 })
    expect(f.mock.calls[0]?.[0]).toBe('/api/v1/market/BTC-USD/ohlcv?limit=10')
    await api.signals('BUY')
    expect(f.mock.calls[1]?.[0]).toBe('/api/v1/signals?decision=BUY')
  })

  it('sends JSON bodies for POST endpoints', async () => {
    const f = capture()
    await api.portfolio({ equity: 1000, positions: [{ symbol: 'AAPL', quantity: 1, entry_price: 100 }] })
    const [url, init] = f.mock.calls[0] ?? []
    expect(url).toBe('/api/v1/risk/portfolio')
    expect(init.method).toBe('POST')
    expect(JSON.parse(init.body)).toMatchObject({ equity: 1000 })
    expect(init.headers['Content-Type']).toBe('application/json')
  })
})
