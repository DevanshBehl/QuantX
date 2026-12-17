import { afterEach, describe, expect, it, vi } from 'vitest'

import { ApiError, apiFetch } from '../services/apiClient'

function mockFetch(status: number, body: unknown) {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status })))
}

afterEach(() => vi.unstubAllGlobals())

describe('apiFetch', () => {
  it('returns parsed JSON on success', async () => {
    mockFetch(200, { status: 'ok' })
    await expect(apiFetch('/health')).resolves.toEqual({ status: 'ok' })
  })

  it('maps the error envelope to a typed ApiError', async () => {
    mockFetch(404, { error: { code: 'ASSET_NOT_FOUND', message: 'nope', details: { symbol: 'XYZ' } } })
    const err = await apiFetch('/market/XYZ/ohlcv').catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err).toMatchObject({ status: 404, code: 'ASSET_NOT_FOUND', details: { symbol: 'XYZ' } })
  })

  it('reports a network failure distinctly', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(apiFetch('/health')).rejects.toMatchObject({ code: 'NETWORK_ERROR', status: 0 })
  })
})
