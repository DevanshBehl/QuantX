import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, within } from '@testing-library/react'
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
  it('links to all 8 workspaces in the design order', () => {
    renderAt('/')
    expect(PAGES).toHaveLength(8)
    const nav = screen.getByRole('navigation', { name: 'Main' })
    const names = PAGES.map((p) => p.title)
    expect(names).toEqual(['Overview', 'Market Scanner', 'Asset Research', 'Market Surveillance',
      'Predictive Research', 'Decision Intelligence', 'Risk & Exposure', 'Backtesting'])
    for (const p of PAGES) expect(within(nav).getByRole('link', { name: p.title })).toHaveAttribute('href', p.path)
  })

  it('always shows the disclaimer', () => {
    renderAt('/app/risk')
    expect(screen.getByRole('note')).toHaveTextContent('not investment advice')
  })

  it('collapses the navigation to an icon rail and keeps link names', () => {
    renderAt('/app/risk')
    fireEvent.click(screen.getByRole('button', { name: 'Collapse navigation' }))
    expect(screen.getByRole('link', { name: 'Risk & Exposure' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Expand navigation' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Expand navigation' }))
  })

  it('shows the workspace in the breadcrumb and a not-found page', () => {
    renderAt('/app/risk')
    expect(within(screen.getByRole('navigation', { name: 'Breadcrumb' })).getByText('Risk & Exposure')).toBeInTheDocument()
    renderAt('/nope')
    expect(screen.getByText(/Page not found/)).toBeInTheDocument()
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
