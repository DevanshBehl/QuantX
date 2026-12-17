import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'

import App from '../App'
import { DataNatureBadge } from '../components/ui/DataNatureBadge'
import { PAGES } from '../pages/registry'

afterEach(() => vi.unstubAllGlobals())

function renderAt(path: string) {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('offline')))
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('App shell', () => {
  it('links to all 8 pages', () => {
    renderAt('/')
    expect(PAGES).toHaveLength(8)
    for (const p of PAGES) expect(screen.getByRole('link', { name: p.title })).toBeInTheDocument()
  })

  it('always shows the disclaimer', () => {
    renderAt('/risk')
    expect(screen.getByRole('note')).toHaveTextContent('not investment advice')
  })

  it('shows offline status when the backend is unreachable', async () => {
    renderAt('/')
    expect(await screen.findByText('Backend offline')).toBeInTheDocument()
  })
})

describe('DataNatureBadge', () => {
  it.each([
    ['historical', 'HISTORICAL'],
    ['model_estimate', 'MODEL ESTIMATE'],
    ['simulated', 'SIMULATED'],
  ] as const)('labels %s data with text, not just color', (nature, label) => {
    render(<DataNatureBadge nature={nature} />)
    expect(screen.getByText(label)).toBeInTheDocument()
  })
})
