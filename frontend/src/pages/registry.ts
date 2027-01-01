import type { IconName } from '../components/ui/Icon'
import type { DataNature } from '../theme/tokens'

/**
 * The 10 research workspaces (design.md §4, plus Market Indices and Forecast Diary): labels, order and routes are fixed here, so the
 * navigation, breadcrumbs and page titles never disagree.
 */
export interface PageDef {
  path: string // where the navigation link goes
  route: string // the router pattern
  title: string
  subtitle: string
  icon: IconName
  nature: DataNature
  phase: string // 'built' or the week it lands
}

export const APP = '/app'

export const PAGES: PageDef[] = [
  { path: APP, route: APP, title: 'Overview', icon: 'overview', nature: 'historical', phase: 'built',
    subtitle: 'Data coverage, model state, alert counts and the latest backtest.' },
  { path: `${APP}/scanner`, route: `${APP}/scanner`, title: 'Market Scanner', icon: 'scanner', nature: 'model_estimate', phase: 'built',
    subtitle: 'Compare the asset universe and find assets worth investigating.' },
  { path: `${APP}/indices`, route: `${APP}/indices/:symbol?`, title: 'Market Indices', icon: 'indices', nature: 'historical', phase: 'built',
    subtitle: 'Nifty 50, Nasdaq 100 and other major indices, tracked side by side.' },
  { path: `${APP}/assets/SPY`, route: `${APP}/assets/:symbol`, title: 'Asset Research', icon: 'asset', nature: 'historical', phase: 'built',
    subtitle: "One asset's daily price action, indicators and data coverage." },
  { path: `${APP}/surveillance`, route: `${APP}/surveillance/:symbol?`, title: 'Market Surveillance', icon: 'surveillance', nature: 'model_estimate', phase: 'built',
    subtitle: 'Statistical price-volume anomalies and the evidence behind each alert.' },
  { path: `${APP}/predictions`, route: `${APP}/predictions/:symbol?`, title: 'Predictive Research', icon: 'predictions', nature: 'model_estimate', phase: 'built',
    subtitle: 'Direction probabilities and whether they can be trusted.' },
  { path: `${APP}/diary`, route: `${APP}/diary`, title: 'Forecast Diary', icon: 'diary', nature: 'model_estimate', phase: 'built',
    subtitle: 'Forecasts saved each day before the outcome, then scored.' },
  { path: `${APP}/decisions`, route: `${APP}/decisions/:symbol?`, title: 'Decision Intelligence', icon: 'decisions', nature: 'model_estimate', phase: 'built',
    subtitle: 'What the decision engine concluded for each asset, and why.' },
  { path: `${APP}/risk`, route: `${APP}/risk/:symbol?`, title: 'Risk & Exposure', icon: 'risk', nature: 'simulated', phase: 'built',
    subtitle: 'Volatility, stops and targets, position sizing and simulated exposure.' },
  { path: `${APP}/backtesting`, route: `${APP}/backtesting/:id?`, title: 'Backtesting', icon: 'backtesting', nature: 'simulated', phase: 'built',
    subtitle: 'Out-of-sample strategy runs against buy-and-hold, with costs.' },
]

/** The workspaces in order, under three headings (`size` is the number of pages in each). */
export const PAGE_GROUPS = [
  { title: 'Markets', size: 4 },
  { title: 'Analysis', size: 3 },
  { title: 'Simulation', size: 3 },
].map((g, i, all) => {
  const from = all.slice(0, i).reduce((n, x) => n + x.size, 0)
  return { title: g.title, pages: PAGES.slice(from, from + g.size) }
})

/** The page a URL belongs to (longest matching prefix), for breadcrumbs. */
export function pageFor(pathname: string): PageDef | undefined {
  const base = (p: PageDef) => p.route.split('/:')[0]!
  return [...PAGES]
    .filter((p) => pathname === base(p) || pathname.startsWith(`${base(p)}/`))
    .sort((a, b) => base(b).length - base(a).length)[0]
}

export const indexPath = (symbol: string) => `${APP}/indices/${encodeURIComponent(symbol)}`
export const assetPath = (symbol: string) => `${APP}/assets/${encodeURIComponent(symbol)}`
