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
  it('links to all 10 workspaces in the design order', async () => {
    renderAt('/app')
    expect(PAGES).toHaveLength(10)
    const nav = screen.getByRole('navigation', { name: 'Main' })
    const names = PAGES.map((p) => p.title)
    expect(names).toEqual(['Overview', 'Market Scanner', 'Market Indices', 'Asset Research', 'Market Surveillance',
      'Predictive Research', 'Forecast Diary', 'Decision Intelligence', 'Risk & Exposure', 'Backtesting'])
    for (const p of PAGES) expect(within(nav).getByRole('link', { name: p.title })).toHaveAttribute('href', p.path)
    expect(await screen.findByRole('heading', { name: 'Overview' })).toBeInTheDocument()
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
    expect(screen.getAllByText(/Page not found/)[0]).toBeInTheDocument()
  })

  it('opens the search with the keyboard and jumps to a workspace', async () => {
    renderAt('/app/risk')
    fireEvent.keyDown(window, { key: 'k', metaKey: true })
    const field = screen.getByRole('combobox', { name: 'Search workspaces and assets' })
    expect(field).toHaveFocus()
    expect(screen.getAllByRole('option')).toHaveLength(10)
    fireEvent.change(field, { target: { value: 'market' } })
    expect(screen.getAllByRole('option').map((o) => o.textContent)).toEqual(['Market ScannerWorkspace', 'Market IndicesWorkspace', 'Market SurveillanceWorkspace'])
    fireEvent.keyDown(field, { key: 'ArrowDown' })
    expect(screen.getAllByRole('option')[1]).toHaveAttribute('aria-selected', 'true')
    fireEvent.change(field, { target: { value: 'nothing like this' } })
    expect(screen.getByText(/Nothing matches/)).toBeInTheDocument()
    fireEvent.change(field, { target: { value: 'scanner' } })
    fireEvent.keyDown(field, { key: 'Enter' })
    expect(screen.queryByRole('dialog', { name: 'Search' })).toBeNull()
    expect(within(screen.getByRole('navigation', { name: 'Breadcrumb' })).getByText('Market Scanner')).toBeInTheDocument()
  })

  it('closes the search with Escape', () => {
    renderAt('/app/risk')
    fireEvent.click(screen.getByRole('button', { name: 'Search workspaces and assets' }))
    fireEvent.keyDown(screen.getByRole('combobox', { name: 'Search workspaces and assets' }), { key: 'Escape' })
    expect(screen.queryByRole('dialog', { name: 'Search' })).toBeNull()
  })

  it('shows offline status when the backend is unreachable', async () => {
    renderAt('/app')
    expect(await screen.findByText('Backend offline')).toBeInTheDocument()
  })
})

describe('Landing page', () => {
  it('introduces the product, links into the app and states its limits', async () => {
    renderAt('/')
    expect(await screen.findByRole('heading', { level: 1, name: /See the signals/ })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Explore the Research Platform' })).toHaveAttribute('href', '/app')
    expect(screen.getByRole('link', { name: 'Explore the Methodology' })).toHaveAttribute('href', '#methodology')
    expect(screen.getByText('ILLUSTRATIVE')).toBeInTheDocument() // preview values are labelled
    expect(screen.getAllByRole('note').some((n) => n.textContent?.includes('cannot establish intent'))).toBe(true)
    for (const id of ['platform', 'methodology', 'research']) expect(document.getElementById(id)).not.toBeNull()
    expect(screen.queryByRole('navigation', { name: 'Main' })).toBeNull() // no app sidebar here
  })

  it('has a keyboard-accessible mobile menu', async () => {
    renderAt('/')
    const toggle = await screen.findByRole('button', { name: 'Open menu' })
    fireEvent.click(toggle)
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    expect(document.getElementById('mobile-menu')).not.toBeNull()
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(screen.getByRole('button', { name: 'Open menu' })).toHaveAttribute('aria-expanded', 'false')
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
