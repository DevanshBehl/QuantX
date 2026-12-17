import type { DataNature } from '../theme/tokens'

/** The 8 dashboard pages (plan.md §19.3). Routes are fixed here; content lands in later phases. */
export interface PageDef {
  path: string
  route: string
  title: string
  nature: DataNature
  phase: string
  summary: string
}

export const PAGES: PageDef[] = [
  { path: '/', route: '/', title: 'Overview', nature: 'historical', phase: 'Week 12',
    summary: 'KPIs, top anomaly alerts, active model and the latest backtest.' },
  { path: '/scanner', route: '/scanner', title: 'Market Scanner', nature: 'model_estimate', phase: 'Week 10',
    summary: 'Universe table with direction probabilities, decisions and anomaly scores.' },
  { path: '/asset/SPY', route: '/asset/:symbol', title: 'Asset Analysis', nature: 'historical', phase: 'Week 10',
    summary: 'Candlesticks, volume, indicators and data quality for one asset.' },
  { path: '/anomalies', route: '/anomalies', title: 'Manipulation Detection', nature: 'model_estimate', phase: 'Week 11',
    summary: 'Suspicious Activity Score, alerts and evidence. Alerts are not proof of manipulation.' },
  { path: '/predictions', route: '/predictions/:symbol?', title: 'AI Predictions', nature: 'model_estimate', phase: 'Week 11',
    summary: 'Calibrated UP / DOWN / SIDEWAYS probabilities and model evaluation.' },
  { path: '/signals', route: '/signals/:symbol?', title: 'Trading Signals', nature: 'model_estimate', phase: 'Week 11',
    summary: 'BUY / SELL / HOLD / NO TRADE decisions with full rationale.' },
  { path: '/risk', route: '/risk', title: 'Risk Analysis', nature: 'simulated', phase: 'Week 12',
    summary: 'Stops, targets, position sizing, volatility and drawdown.' },
  { path: '/backtests', route: '/backtests/:id?', title: 'Backtesting', nature: 'simulated', phase: 'Week 12',
    summary: 'Simulated equity vs benchmark, drawdown, metrics and trade history.' },
]
