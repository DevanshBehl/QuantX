import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'

import App from '../App'
import { pct, price, yearsBefore } from '../lib/format'
import { pageFor } from '../pages/registry'

afterEach(() => vi.unstubAllGlobals())

const meta = { data_as_of: '2026-12-18', model_version: 'logreg-test', data_nature: 'model_estimate' }
const thresholds = { theta_buy: 0.45, theta_sell: 0.45, delta: 0.1, rho_min: 0.005, sas_veto: 65, sas_caution: 40, min_rr: 1.5 }
const signal = (symbol: string, decision: string, up: number, c1: number | null, sas: number | null, reasons = ['MODEL_UNRELIABLE']) => ({
  symbol, as_of: '2026-12-18', decision, probabilities: { up, down: (1 - up) / 2, sideways: (1 - up) / 2 },
  prediction_status: decision === 'NO_TRADE' ? 'ABSTAIN' : 'OK', abstain_reasons: decision === 'NO_TRADE' ? ['HIGH_ENTROPY'] : [],
  expected_return_gross: 0.011, expected_return_net: 0.008, entry_reference_price: 100, stop_loss: 95, take_profit: 107.5,
  risk_reward: 1.5, position_size_pct: 0, manipulation_risk: { score: sas, category: sas === null ? null : sas >= 65 ? 'HIGH' : 'LOW' },
  reasons, explanation: `${decision} for ${symbol}`, thresholds_used: thresholds,
  costs_used: { commission_bps: 10, slippage_bps: 5, round_trip: 0.003 }, model_version: 'logreg-test',
  is_model_reliable: false, in_sample: false, change_1d: c1, change_5d: 0.02, meta,
})
const SIGNALS = {
  signals: [signal('SPY', 'NO_TRADE', 0.4, 0.01, 10), signal('AAA', 'BUY', 0.6, -0.02, 70, ['BUY_EDGE']),
            signal('BBB', 'NO_TRADE', 0.3, null, null)],
  counts: { BUY: 1, SELL: 0, HOLD: 0, NO_TRADE: 2 },
  meta,
}
const ALERT = {
  symbol: 'AMC', detection_date: '2021-01-28', score: 89.5, category: 'CRITICAL', pattern_label: 'PUMP_AND_DUMP_PATTERN',
  indicators: { z_ret: -14.4, z_vol: 4.3, z_range: 4.7, z_ret5: 4.1, vol_ratio: 22.9, if_percentile: 0.9998, rules_fired: ['R2', 'R4'] },
  layers: { statistical: 1, rules: 0.45, isolation_forest: 1 },
  explanation: 'AMC on 2021-01-28: score 90.', label_source: 'unlabeled', detector_version: 'detector-1.0',
  limitations: 'not proof', episode: { start: '2021-01-19', end: '2021-02-10', days: 16 },
}
const DETECTOR = { layer_weights: { statistical: 0.35, rules: 0.35, isolation_forest: 0.3 }, category_cuts: [40, 65, 85] }
const ASSETS = [{ symbol: 'SPY', name: 'S&P 500 ETF', asset_type: 'etf', group: 'pool', currency: 'USD', bars: 3000, first_date: '2014-01-02', last_date: '2026-12-18' }]
const EVALUATION = {
  version: 'logreg-test', model_type: 'logreg', calibration_method: 'sigmoid', classes: ['DOWN', 'SIDEWAYS', 'UP'], horizon: 5,
  is_reliable: false, trained_on: 'train+val', training_period: null,
  calibration_fit: null, calibration_holdout: { rows: 2362, start: '2022-02-18', end: '2022-06-25' },
  holdout_metrics: {
    none: { n: 2362, log_loss: 1.1067, brier: 0.668, ece: 0.0797, accuracy: 0.3755, confusion_matrix: [[4, 561, 259], [2, 660, 234], [3, 416, 223]] },
    sigmoid: { n: 2362, log_loss: 1.1018, brier: 0.666, ece: 0.0635, accuracy: 0.3772, log_loss_skill: 0.0111, confusion_matrix: [[0, 579, 245], [0, 675, 221], [0, 426, 216]] },
  },
  cv_mean: { log_loss: 1.0716, ece: 0.0223 },
  reliability: { reliable: false, max_ece: 0.05, ece: 0.0635, ece_ok: false, beats_climatology: true, curves_in_bands: false, bins_checked: 7,
    misses: [{ class: 'UP', bin: 3, predicted: 0.35, lo: 0.245, hi: 0.286 }], checked_on: 'calibration holdout', provisional: true },
  curves: { after: { up: { prob_pred: [0.27, 0.35], prob_true: [0.21, 0.27] } } },
  abstention_share: 1, abstention_reasons: { MODEL_UNRELIABLE: 1, HIGH_ENTROPY: 0.95 },
  coverage_curve: [{ threshold: 0.33, coverage: 1, rows: 2362, accuracy: 0.377 }], data_snapshot_sha256: 'd'.repeat(64),
  climatology_holdout: { log_loss: 1.1142, brier: 0.6754 },
  feature_importance: { method: 'mean_abs_coefficient', source_version: 'logreg-base', values: [{ feature: 'hv_20', share: 0.2 }, { feature: 'atr_pct_14', share: 0.1 }] },
  test_metrics: { log_loss: 1.0765, log_loss_skill: 0.0105, ece: 0.0258 }, test_evaluated_at: '2026-12-23T07:35:56+00:00',
  climatology_test: { log_loss: 1.0879, brier: 0.6593 },
}

/** Fetch stub: the longest route key contained in the URL answers; anything else is offline. */
function renderAt(path: string, routes: Record<string, unknown>) {
  vi.stubGlobal('fetch', vi.fn((url: string, init?: RequestInit) => {
    // keys match a URL substring; a "POST " prefix matches only POST requests
    const method = init?.method ?? 'GET'
    const key = Object.keys(routes)
      .filter((k) => (k.startsWith('POST ') ? method === 'POST' && url.includes(k.slice(5)) : method === 'GET' && url.includes(k)))
      .sort((a, b) => b.length - a.length)[0]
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

const DIARY = {
  meta, updated_at: new Date().toISOString(), started_at: '2027-01-02T00:46:00+00:00', runs: 9, intact: true, range_share: 0.8, saved: 132, scored: 33,
  last_notes: { already: [], late: [], unavailable: [], not_updated: ['GME'], problems: [] },
  days: [{ date: '2027-01-04', saved: 33, missed: 0 }, { date: '2027-01-05', saved: 0, missed: 33 }], missed: [{ symbol: 'SPY', date: '2027-01-05' }],
  ranges: [{ group: 'US stocks and ETFs', sessions: 5, scored: 20, periods: 1, shown: 'formula', inside: 0.75, inside_simple: 0.85, volatility_error: 0.41, volatility_error_simple: 0.44 }],
  direction: [{ model: 'Global index funds', scored: 7, periods: 1, log_loss: 1.12, log_loss_simple: 1.05, right: 0.29, right_simple: 0.43 }],
  course: [], versions: [],
  latest: [{ symbol: 'SPY', currency: 'USD', as_of: '2027-01-04', made_at: '2027-01-05T00:46:00+00:00', sessions: 20, close: 720, range_low: 690, range_high: 751, probabilities: null, outcome: null }],
  recent: [{ symbol: 'SPY', currency: 'USD', as_of: '2026-12-31', made_at: '2027-01-02T00:46:00+00:00', sessions: 5, close: 719, range_low: 700, range_high: 740, probabilities: { up: 0.4, sideways: 0.3, down: 0.3 },
    outcome: { date: '2027-01-08', price: 745.5, move: 0.0369, inside: false, direction: 'UP' } }],
}

describe('Forecast Diary', () => {
  it('shows scores beside the simple guesses, misses and results', async () => {
    renderAt('/app/diary', { '/diary': DIARY })
    const ranges = await screen.findByRole('table', { name: 'Range and volatility scores' })
    expect(within(ranges).getByText('75%')).toBeInTheDocument()
    expect(within(ranges).getByText('85%')).toBeInTheDocument()
    expect(within(screen.getByRole('table', { name: 'Direction scores' })).getByText('1.050')).toBeInTheDocument()
    expect(screen.getByLabelText('2027-01-05: 0 saved, 33 missed')).toBeInTheDocument()
    expect(screen.getByText(/could not be downloaded for GME/)).toBeInTheDocument()
    const results = screen.getByRole('table', { name: 'Latest results' })
    expect(within(results).getByText('OUTSIDE')).toBeInTheDocument()
    expect(within(results).getByText('745.50')).toBeInTheDocument()
    fireEvent.click(within(screen.getByRole('group', { name: 'Newest forecasts: length' })).getByRole('button', { name: '20 sessions' }))
    expect(within(screen.getByRole('table', { name: 'Newest forecasts' })).getByText('690.00 to 751.00')).toBeInTheDocument()
  })

  it('says so when nothing is saved, and when the daily run stopped or the record changed', async () => {
    const empty = renderAt('/app/diary', { '/diary': { ...DIARY, updated_at: null } })
    expect(await screen.findByText(/No forecast is saved yet/)).toBeInTheDocument()
    empty.unmount()
    const old = new Date(Date.now() - 48 * 3600 * 1000).toISOString()
    renderAt('/app/diary', { '/diary': { ...DIARY, updated_at: old, intact: false } })
    expect(await screen.findByText(/last daily run is more than a day and a half old/)).toBeInTheDocument()
    expect(screen.getByText(/do not trust these scores/)).toBeInTheDocument()
  })
})

describe('Market Scanner', () => {
  it('lists every asset with its decision and warns that the model is unreliable', async () => {
    renderAt('/app/scanner', { '/signals': SIGNALS })
    const table = await screen.findByRole('table')
    expect(within(table).getAllByRole('row')).toHaveLength(4)
    expect(within(table).getByText('BUY')).toBeInTheDocument()
    expect(screen.getByText(/not passed the reliability rule/)).toBeInTheDocument()
    expect(within(table).getByRole('link', { name: 'AAA' })).toHaveAttribute('href', '/app/assets/AAA')
    expect(within(table).getByText('Not available')).toBeInTheDocument() // missing SAS is never shown as 0
  })

  it('filters by decision with a removable chip, and sorts by column', async () => {
    renderAt('/app/scanner', { '/signals': SIGNALS })
    await screen.findByRole('table')
    fireEvent.change(screen.getByLabelText('Decision'), { target: { value: 'BUY' } })
    expect(screen.getAllByRole('row')).toHaveLength(2)
    fireEvent.click(screen.getByRole('button', { name: /Remove filter Decision: Buy/ }))
    expect(screen.getAllByRole('row')).toHaveLength(4)
    fireEvent.click(screen.getByRole('button', { name: /Anomaly score/ })) // descending first
    expect(within(screen.getAllByRole('row')[1]!).getByText('AAA')).toBeInTheDocument()
    expect(within(screen.getAllByRole('row')[3]!).getByText('BBB')).toBeInTheDocument() // missing sorts last
  })

  it('shows the API error instead of an empty table', async () => {
    renderAt('/app/scanner', {})
    expect(await screen.findByRole('alert')).toBeInTheDocument()
  })
})

describe('Asset Research', () => {
  it('renders the asset header and the data-quality panel', async () => {
    renderAt('/app/assets/spy', {
      '/assets': ASSETS,
      '/data/quality': { symbol: 'SPY', rows_stored: 3000, rejected: 0, duplicates: 0, gaps: 2, run_at: '2026-12-18T00:00:00', snapshot_sha256: 'db51056fabc' },
    })
    expect(await screen.findByRole('heading', { name: 'SPY · S&P 500 ETF' })).toBeInTheDocument()
    expect(await screen.findByText('db51056f')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '1 year' })).toHaveAttribute('aria-pressed', 'true')
  })
})

const NIFTYBEES = { symbol: 'NIFTYBEES.NS', name: 'Nippon Nifty 50 BeES', asset_type: 'etf', group: 'global', currency: 'INR', bars: 4000, first_date: '2010-01-04', last_date: '2026-12-31' }
const FUNDS = {
  meta, missing: [], note: null,
  model: { version: 'global_funds-test', horizon: 5, is_reliable: false, cv_skill: 0.0077, holdout_skill: -0.0047, holdout_ece: 0.086, holdout_start: '2022-02-17', holdout_end: '2022-06-23', holdout_rows: 604 },
  funds: [{ symbol: 'NIFTYBEES.NS', name: 'Nippon Nifty 50 BeES', follows: 'Nifty 50', currency: 'INR', includes_dividends: true, last_date: '2026-12-31', last_close: 290.5, change_1d: 0.01, change_1m: -0.02, change_1y: 0.1,
    estimate: { as_of: '2026-12-24', probabilities: { up: 0.4, down: 0.3, sideways: 0.3 }, status: 'ABSTAIN', abstain_reasons: ['MODEL_UNRELIABLE'] } }],
}

const CURRENCIES = { missing: [], currencies: [{ code: 'USD', per_usd: 1, as_of: null }, { code: 'INR', per_usd: 93.6, as_of: '2026-12-30' }, { code: 'GBP', per_usd: 0.79, as_of: '2026-12-30' }] }
const PORTFOLIO = {
  currency: 'USD', fx_as_of: null, exposure_by_asset: [], gross_exposure: 0, market_value: 0, cash: 100000, cash_pct: 1, open_risk: 0,
  portfolio_vol: null, current_drawdown: null, max_drawdown_1y: null, limit_breaches: [], meta,
}

describe('Market Indices', () => {
  const index = (symbol: string, name: string, change_1y: number | null) => ({
    symbol, name, exchange: null, currency: symbol === '^NSEI' ? 'INR' : 'USD', first_date: '2010-01-04', last_date: '2026-12-18', last_close: 24000,
    change_1d: 0.01, change_1m: -0.02, change_1y, change_5y: 0.5, hv_20: 0.12, high_1y: 25000, low_1y: 20000, from_high_1y: -0.04, max_drawdown_1y: -0.15,
  })
  const routes = {
    '/indices': { meta, missing: ['^FTSE'], indices: [index('^NSEI', 'NIFTY 50', null), index('^GSPC', 'S&P 500', 0.1), index('^NDX', 'NASDAQ 100', 0.2)] },
    '/funds': FUNDS,
    '/currencies': CURRENCIES,
    '/indices/compare': { meta, base_date: '2021-12-24', dates: ['2021-12-24', '2026-12-18'], series: { '^NSEI': [100, 150], '^GSPC': [100, 160], '^NDX': [100, null] } },
    '/indices/alerts': { meta, lookback_days: 365, alerts: [{ symbol: '^NSEI', name: 'NIFTY 50', date: '2024-06-04', level: 'EXTREME', kind: 'DAY_FALL', percentile: 1,
      change_1d: -0.059, change_5d: -0.044, range_pct: 0.08, z_ret: -12, z_ret5: -3, z_range: 6, vol_expansion: 1.9,
      episode: { start: '2024-06-03', end: '2024-06-05', days: 3 }, explanation: '-5.9% in one day.' }] },
    '/ohlcv': { meta, symbol: '^NSEI', bars: [] },
  }

  it('shows fund estimates with the evidence against them', async () => {
    renderAt('/app/indices', routes)
    const table = await screen.findByRole('table', { name: 'Index funds outside the US' })
    expect(within(table).getByRole('img', { name: /Probability up 40.0%/ })).toBeInTheDocument()
    expect(within(table).getByText(/from 2026-12-24/)).toBeInTheDocument()
    expect(screen.getByText('NOT RELIABLE').closest('p')).toHaveTextContent('0.8% lower in cross-validation and 0.5% higher on later data')
  })

  it('compares growth in one currency on request', async () => {
    renderAt('/app/indices', routes)
    const select = await screen.findByLabelText('Comparison currency')
    await within(select).findByRole('option', { name: 'INR' })
    fireEvent.change(select, { target: { value: 'INR' } })
    expect(await screen.findByText(/Converted to INR/)).toBeInTheDocument()
    await waitFor(() => expect(vi.mocked(fetch).mock.calls.some((c) => /compare\?.*currency=INR/.test(String(c[0])))).toBe(true))
  })

  it('lists the indices, sorts them and names the ones without data', async () => {
    renderAt('/app/indices', routes)
    const table = await screen.findByRole('table', { name: 'Market indices' })
    const names = () => within(table).getAllByRole('link').map((a) => a.textContent)
    expect(names()).toEqual(['NIFTY 50', 'S&P 500', 'NASDAQ 100'])
    expect(within(table).getByRole('link', { name: 'NIFTY 50' })).toHaveAttribute('href', '/app/indices/%5ENSEI')
    fireEvent.click(within(table).getByRole('button', { name: /^1 year/ }))
    expect(names()).toEqual(['NASDAQ 100', 'S&P 500', 'NIFTY 50']) // missing sorts last
    expect(screen.getByText('^FTSE')).toBeInTheDocument()
    expect(await screen.findByText(/100 on 2021-12-24.*NIFTY 50 150/)).toBeInTheDocument()
  })

  it('opens the index in the URL and removes one from the comparison', async () => {
    renderAt('/app/indices/%5ENDX', routes)
    expect(await screen.findByRole('heading', { name: 'NASDAQ 100 (^NDX)' })).toBeInTheDocument()
    const group = screen.getByRole('group', { name: 'Indices to compare' })
    fireEvent.click(within(group).getByRole('button', { name: 'NIFTY 50' }))
    expect(within(group).getByRole('button', { name: 'NIFTY 50' })).toHaveAttribute('aria-pressed', 'false')
  })

  it('lists unusual moves and asks the API for the chosen level', async () => {
    renderAt('/app/indices', routes)
    const table = await screen.findByRole('table', { name: 'Unusual index moves' })
    expect(within(table).getByText('EXTREME')).toBeInTheDocument()
    expect(within(table).getByText('One-day fall')).toBeInTheDocument()
    expect(within(table).getByText('-5.9% in one day.')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Level'), { target: { value: 'extreme' } })
    await screen.findByRole('table', { name: 'Unusual index moves' })
    const urls = vi.mocked(fetch).mock.calls.map((c) => String(c[0]))
    expect(urls.some((u) => u.includes('/indices/alerts?min_level=extreme&lookback_days=365'))).toBe(true)
  })

  it('keeps indices and funds outside the US out of the asset pickers', async () => {
    renderAt('/app/surveillance', { '/assets': [...ASSETS, { ...ASSETS[0], symbol: '^NSEI', asset_type: 'index', group: 'index' }, NIFTYBEES] })
    expect(await screen.findByRole('option', { name: /^SPY/ })).toBeInTheDocument()
    expect(screen.queryByRole('option', { name: /NSEI/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('option', { name: /NIFTYBEES/ })).not.toBeInTheDocument() // no main-model results
  })
})

describe('Market Surveillance', () => {
  it('lists alerts and shows the evidence, without calling them manipulation', async () => {
    renderAt('/app/surveillance', {
      '/assets': ASSETS,
      '/anomalies/scan': { meta, ...DETECTOR, min_category: 'MODERATE', lookback_days: 365, alerts: [ALERT] },
      '/anomalies/AMC': { meta, ...DETECTOR, symbol: 'AMC', scores: [{ date: '2021-01-28', score: 89.5, category: 'CRITICAL' }], alerts: [ALERT] },
    })
    const table = await screen.findByRole('table')
    expect(within(table).getByText('AMC')).toBeInTheDocument()
    expect(screen.getAllByRole('note').some((n) => n.textContent?.includes('not proof of manipulation'))).toBe(true)
    const evidence = screen.getByRole('complementary', { name: 'Alert evidence' })
    expect(within(evidence).getByText('89.5')).toBeInTheDocument()
    expect(within(evidence).getByText('Statistical outliers')).toBeInTheDocument()
    expect(within(evidence).getByText('Rapid reversal')).toBeInTheDocument()
    expect(within(evidence).getAllByText('(fired)')).toHaveLength(2)
    expect(screen.queryByText(/confirmed manipulation/i)).toBeNull()
  })

  it('opens the alert named in the URL', async () => {
    const older = { ...ALERT, detection_date: '2020-06-01', score: 70, category: 'HIGH' }
    renderAt('/app/surveillance/AMC?date=2020-06-01', {
      '/assets': ASSETS,
      '/anomalies/AMC': { meta, ...DETECTOR, symbol: 'AMC', scores: [], alerts: [ALERT, older] },
    })
    const evidence = await screen.findByRole('complementary', { name: 'Alert evidence' })
    expect(await within(evidence).findByText('AMC · 2020-06-01')).toBeInTheDocument()
  })

  it('says when there are no alerts', async () => {
    renderAt('/app/surveillance', { '/assets': ASSETS, '/anomalies/scan': { meta, ...DETECTOR, min_category: 'MODERATE', lookback_days: 365, alerts: [] } })
    expect(await screen.findByText(/No alerts at or above this category/)).toBeInTheDocument()
  })
})

describe('Predictive Research', () => {
  it('shows the estimate, abstention reasons and the failed reliability rule', async () => {
    renderAt('/app/predictions/SPY', {
      '/assets': ASSETS,
      '/predictions/SPY': { symbol: 'SPY', as_of: '2026-12-18', horizon: 5, probabilities: { up: 0.31, down: 0.22, sideways: 0.47 }, predicted_class: null,
        status: 'ABSTAIN', abstain_reasons: ['HIGH_ENTROPY'], calibration_method: 'sigmoid', model_version: 'logreg-test', is_model_reliable: false, in_sample: false, meta },
      '/predictions/SPY/history': { symbol: 'SPY', walk_forward_run: 'wf-test', meta, points: [] },
      '/models': [{ version: 'logreg-test', model_type: 'logreg', calibration_method: 'sigmoid', horizon: 5, threshold_mode: 'vol_scaled', threshold_k: 0.5,
        is_active: true, is_reliable: false, data_snapshot_sha256: 'd', created_at: '2026-12-22T00:00:00', metrics: { calib: { log_loss: 1.1, ece: 0.06 } } }],
      '/evaluation': EVALUATION,
    })
    expect(await screen.findByText('ABSTAINED')).toBeInTheDocument()
    expect(screen.getByText(/spread almost evenly/)).toBeInTheDocument()
    expect(await screen.findByText('Calibration error (ECE) at most 0.05')).toBeInTheDocument()
    expect(screen.getAllByRole('img', { name: 'failed' })).toHaveLength(2) // ECE and bands fail
    expect(screen.getAllByRole('img', { name: 'passed' })).toHaveLength(1) // beats climatology
    expect(screen.getByText(/Up, bin 3/)).toBeInTheDocument()
    expect(screen.getByText('No walk-forward predictions for this asset.')).toBeInTheDocument()
    expect(screen.getByText('Sigmoid (Platt)', { selector: 'th' })).toBeInTheDocument()
    // LR vs climatology on the same holdout, and what the model leans on
    const comparison = screen.getByRole('region', { name: 'Model comparison' })
    expect(within(comparison).getByText('Climatology (training base rates)')).toBeInTheDocument()
    expect(within(comparison).getByText('1.1142')).toBeInTheDocument()
    expect(within(comparison).getByRole('columnheader', { name: 'Test log loss' })).toBeInTheDocument()
    expect(within(comparison).getByText('1.0879')).toBeInTheDocument() // climatology on the test split
    expect(within(comparison).getByText(/evaluated once on/)).toBeInTheDocument()
    const importance = screen.getByRole('region', { name: 'Feature importance' })
    expect(within(importance).getByText('20-day volatility')).toBeInTheDocument()
    expect(within(importance).getByText(/mean \|coefficient\|/)).toBeInTheDocument()
  })
})

describe('Decision Intelligence', () => {
  it('explains NO TRADE as a first-class outcome with its reasons and conditions', async () => {
    renderAt('/app/decisions/SPY', { '/signals': SIGNALS, '/signals/SPY': signal('SPY', 'NO_TRADE', 0.4, 0.01, 10) })
    expect(await screen.findByText('The engine abstained.')).toBeInTheDocument()
    expect(screen.getByText(/has not passed the reliability rule, so its probabilities/)).toBeInTheDocument()
    const conditions = screen.getByRole('table')
    expect(within(within(conditions).getByRole('row', { name: /Model reliable/ })).getByText('fail')).toBeInTheDocument()
    expect(within(within(conditions).getByRole('row', { name: /Risk \/ reward/ })).getByText('pass')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /execute|place order|submit|trade now/i })).toBeNull()
  })
})

describe('Decision Intelligence thresholds', () => {
  it('recomputes one decision with exploratory thresholds and can reset', async () => {
    const view = renderAt('/app/decisions/SPY', { '/signals': SIGNALS, '/signals/SPY': signal('SPY', 'NO_TRADE', 0.4, 0.01, 10) })
    fireEvent.click(await screen.findByRole('button', { name: 'Thresholds' }))
    const dialog = screen.getByRole('dialog', { name: 'Decision thresholds' })
    expect(within(dialog).getAllByText('frozen 0.45')).toHaveLength(2)
    fireEvent.change(within(dialog).getByLabelText(/Minimum probability of up to buy/), { target: { value: '0.3' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Recompute decision' }))
    expect(await screen.findByText('Exploring thresholds.')).toBeInTheDocument()
    expect(screen.getByText(/minimum probability of up to buy = 0.3/)).toBeInTheDocument()
    const urls = (fetch as unknown as { mock: { calls: [string][] } }).mock.calls.map((c) => c[0])
    expect(urls.some((u) => u.includes('/signals/SPY') && u.includes('theta_buy=0.3'))).toBe(true)
    fireEvent.click(screen.getByRole('button', { name: 'Reset to frozen' }))
    expect(screen.queryByText('Exploring thresholds.')).toBeNull()
    view.unmount()
  })

  it('rejects out-of-range thresholds and closes on Escape', async () => {
    renderAt('/app/decisions/SPY', { '/signals': SIGNALS, '/signals/SPY': signal('SPY', 'NO_TRADE', 0.4, 0.01, 10) })
    fireEvent.click(await screen.findByRole('button', { name: 'Thresholds' }))
    const dialog = screen.getByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText(/Anomaly score that blocks trading/), { target: { value: '150' } })
    expect(within(dialog).getByRole('button', { name: 'Recompute decision' })).toBeDisabled()
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('draws the entry / stop / target ladder', async () => {
    renderAt('/app/decisions/SPY', { '/signals': SIGNALS, '/signals/SPY': signal('SPY', 'NO_TRADE', 0.4, 0.01, 10) })
    expect(await screen.findByRole('img', { name: 'Target 107.50, entry 100.00, stop 95.00' })).toBeInTheDocument()
  })
})

const OVERVIEW = {
  meta, universe_size: 26, data_as_of: '2026-12-17', signal_counts: { BUY: 0, SELL: 0, HOLD: 0, NO_TRADE: 26 },
  top_alerts: [ALERT], alert_days: 30, latest_backtest: null, notes: [],
  data_quality: { assets_reported: 26, rows_stored: 108126, rejected: 3, duplicates: 0, gaps: 0, flagged_bars: 15,
    last_ingest: '2026-12-18T09:31:18', snapshots: ['db51056fabc'], stale_assets: ['ETH-USD'] },
  model_summary: { version: 'logreg-test', model_type: 'logreg', calibration_method: 'sigmoid', horizon: 5, is_reliable: false,
    metrics_split: 'calib', metrics: { ece: 0.0635, log_loss_skill: 0.0111 } },
}

describe('Overview', () => {
  it('summarizes coverage, decisions, model health and says when there is no backtest', async () => {
    renderAt('/app', { '/overview': OVERVIEW, '/signals': SIGNALS, '/anomalies/scan': { meta, ...DETECTOR, min_category: 'MODERATE', lookback_days: 30, alerts: [ALERT] } })
    expect(await screen.findByText('No completed run yet')).toBeInTheDocument()
    expect(screen.getByText('Assets covered').closest('div')?.parentElement).toHaveTextContent('26')
    expect(screen.getByText(/failed the reliability rule, so every decision is NO TRADE/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'AMC' })).toHaveAttribute('href', '/app/surveillance/AMC')
    expect(screen.getByRole('link', { name: 'Run a backtest' })).toHaveAttribute('href', '/app/backtesting')
    expect(await screen.findByText(/of 3 assets rose over the last five trading days/)).toBeInTheDocument()
    const data = screen.getByRole('region', { name: 'Data health' })
    expect(within(data).getByText('108,126')).toBeInTheDocument()
    expect(within(data).getByText('STALE DATA')).toBeInTheDocument()
    expect(within(data).getByText('ETH-USD')).toBeInTheDocument()
  })
})

const RISK = {
  symbol: 'SPY', currency: 'USD', as_of: '2026-12-17', atr: 13.6, hv_20: 0.3, hv_60: 0.22, entry_ref: 719.14, stop_loss: 691.84, take_profit: 760.09,
  risk_reward: 1.5, shares: 27, position_value: 19416.78, position_pct: 0.194, risk_amount: 737.07, max_drawdown_hist: -0.337,
  note: 'Stops can gap through.', meta,
}

describe('Risk & Exposure', () => {
  it('shows amounts in the asset currency and converts a mixed portfolio', async () => {
    renderAt('/app/risk/NIFTYBEES.NS', { '/assets': [...ASSETS, NIFTYBEES], '/currencies': CURRENCIES, 'POST /risk/portfolio': { ...PORTFOLIO, fx_as_of: '2026-12-30' }, '/risk/NIFTYBEES.NS': { ...RISK, symbol: 'NIFTYBEES.NS', currency: 'INR' },
      '/indicators': { meta, symbol: 'NIFTYBEES.NS', series: { date: [] } } })
    expect(await screen.findByText('₹737')).toBeInTheDocument()
    expect(screen.getByLabelText('Equity (INR)')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Add position' }))
    fireEvent.change(screen.getByLabelText('Asset 1'), { target: { value: 'NIFTYBEES.NS' } })
    expect(screen.getByLabelText('Account equity (INR)')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Add position' }))
    fireEvent.change(screen.getByLabelText('Asset 2'), { target: { value: 'SPY' } })
    expect(screen.getByLabelText('Account equity (USD)')).toBeInTheDocument()
    expect(await screen.findByText(/Values are converted to USD/)).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Portfolio currency'), { target: { value: 'GBP' } })
    for (const i of [1, 2]) {
      fireEvent.change(screen.getByLabelText(`Quantity ${i}`), { target: { value: '5' } })
      fireEvent.change(screen.getByLabelText(`Entry price ${i}`), { target: { value: '200' } })
    }
    fireEvent.click(screen.getByRole('button', { name: 'Evaluate portfolio' }))
    expect(await screen.findByText(/Converted at the exchange rates of/)).toHaveTextContent('2026-12-30')
    const post = (fetch as unknown as { mock: { calls: [string, RequestInit?][] } }).mock.calls.find((c) => c[1]?.method === 'POST')!
    expect(JSON.parse(String(post[1]!.body))).toMatchObject({ currency: 'GBP', positions: [{ symbol: 'NIFTYBEES.NS' }, { symbol: 'SPY' }] })
  })

  it('forecasts volatility for the asset and for every other one', async () => {
    const horizon = (sessions: number, method: string, volatility: number) => ({ sessions, method, volatility, range_low: 690.5, range_high: 751.25 })
    renderAt('/app/risk/SPY', { '/assets': ASSETS, '/risk/SPY': RISK, '/indicators': { meta, symbol: 'SPY', series: { date: [] } }, '/volatility': {
      meta, range_share: 0.8, checked_from: '2021-01-08', checked_to: '2022-06-25',
      checks: [{ group: 'US stocks and ETFs', sessions: 5, passed: true, improvement: 0.08, range_coverage: 0.8 }, { group: 'Global index funds', sessions: 5, passed: false, improvement: 0.02, range_coverage: 0.78 }],
      forecasts: [
        { symbol: 'NIFTYBEES.NS', name: 'Nifty', currency: 'INR', group: 'Global index funds', as_of: '2026-12-31', close: 288, usual_volatility: 0.12, horizons: [horizon(5, 'simple', 0.09), horizon(20, 'simple', 0.12)] },
        { symbol: 'SPY', name: 'S&P', currency: 'USD', group: 'US stocks and ETFs', as_of: '2026-12-17', close: 719, usual_volatility: 0.2, horizons: [horizon(5, 'formula', 0.25), horizon(20, 'simple', 0.21)] },
      ] } })
    const own = await screen.findByRole('region', { name: 'Volatility forecast for SPY' })
    expect(own).toHaveTextContent('25.0% a year')
    const table = screen.getByRole('table', { name: 'Volatility forecast for all assets and funds' })
    expect(within(table).getAllByText('SIMPLE')).toHaveLength(3)
    expect(within(table).getAllByText('FORMULA')).toHaveLength(1)
    expect(within(table).getByText('calmer than usual')).toBeInTheDocument()
    expect(within(table).getByRole('link', { name: 'NIFTYBEES.NS' })).toHaveAttribute('href', '/app/risk/NIFTYBEES.NS')
    expect(screen.getByText(/the price ranges held 78% to 80%/)).toBeInTheDocument()
  })

  it('does not convert without a stored rate', async () => {
    renderAt('/app/risk/SPY', { '/assets': [...ASSETS, NIFTYBEES], '/risk/SPY': RISK, '/currencies': { currencies: [CURRENCIES.currencies[0]], missing: ['INR', 'GBP'] },
      '/indicators': { meta, symbol: 'SPY', series: { date: [] } } })
    await screen.findByText('$737')
    for (const [i, s] of ['NIFTYBEES.NS', 'SPY'].entries()) {
      fireEvent.click(screen.getByRole('button', { name: 'Add position' }))
      fireEvent.change(screen.getByLabelText(`Asset ${i + 1}`), { target: { value: s } })
    }
    expect(screen.getByText(/No exchange rate is stored for INR/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Evaluate portfolio' })).toBeDisabled()
  })

  it('recalculates sizing with the entered parameters', async () => {
    renderAt('/app/risk/SPY', { '/assets': ASSETS, '/risk/SPY': RISK, '/indicators': { meta, symbol: 'SPY', series: { date: ['2026-12-16', '2026-12-17'], hv_20: [0.29, 0.3], hv_60: [0.22, 0.22], atr_14: [13, 13.6], drawdown: [-0.08, -0.077] } } })
    expect(await screen.findByText('$737')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText(/Risk per trade/), { target: { value: '2' } })
    fireEvent.submit(screen.getByRole('form', { name: 'Sizing inputs' })) // jsdom does not submit on button click
    const urls = () => (fetch as unknown as { mock: { calls: [string][] } }).mock.calls.map((c) => c[0])
    await vi.waitFor(() => expect(urls().some((u) => u.includes('/risk/SPY') && u.includes('risk_per_trade=0.02'))).toBe(true))
    expect(await screen.findByText(/Now -7.7%/)).toBeInTheDocument()
  })

  it('evaluates a simulated portfolio and lists limit breaches', async () => {
    renderAt('/app/risk/SPY', {
      '/assets': ASSETS, '/risk/SPY': RISK, '/indicators': { meta, symbol: 'SPY', series: { date: [] } },
      'POST /risk/portfolio': { exposure_by_asset: [{ symbol: 'SPY', weight: 0.72, unrealized_pnl: 11914 }], gross_exposure: 0.72, market_value: 71914,
        cash: 28086, cash_pct: 0.28, open_risk: 14643, portfolio_vol: 0.2, current_drawdown: -0.05, max_drawdown_1y: -0.2,
        limit_breaches: [{ limit: 'MAX_POSITION', symbol: 'SPY', value: 0.72, max: 0.2 }], meta },
    })
    fireEvent.click(await screen.findByRole('button', { name: 'Add position' }))
    await within(screen.getByLabelText('Asset 1')).findByRole('option', { name: 'SPY' }) // asset list loaded
    fireEvent.change(screen.getByLabelText('Asset 1'), { target: { value: 'SPY' } })
    fireEvent.change(screen.getByLabelText('Quantity 1'), { target: { value: '100' } })
    fireEvent.change(screen.getByLabelText('Entry price 1'), { target: { value: '600' } })
    fireEvent.submit(screen.getByRole('form', { name: 'Simulated positions' }))
    expect(await screen.findByText(/Position above the per-asset limit/)).toBeInTheDocument()
    expect(screen.getByText('Open positions').nextElementSibling).toHaveTextContent('1')
    const call = (fetch as unknown as { mock: { calls: [string, RequestInit?][] } }).mock.calls.find((c) => c[1]?.method === 'POST')!
    expect(JSON.parse(String(call[1]!.body))).toEqual({ equity: 100000, currency: 'USD', positions: [{ symbol: 'SPY', quantity: 100, entry_price: 600 }] })
  })
})

const RUN = {
  run_id: 7, name: 'SPY 2016–2022', status: 'done', includes_test_period: false, error: null, meta,
  config: { symbols: ['SPY'], start: '2016-01-01', end: '2022-06-30', initial_capital: 100000, commission_bps: 10, slippage_bps: 5,
    risk_per_trade: 0.01, k_sl: 2, k_tp: 3, reliability_gate: true, benchmark: 'buy_and_hold' },
  metrics: { total_return: 0, sharpe: null, max_drawdown: 0, n_trades: 0, signal_counts: { BUY: 0, SELL: 0, HOLD: 0, NO_TRADE: 1600 },
    cost_sensitivity: [], walk_forward_run: 'wf-test',
    periods: [
      { period: 'before validation', role: 'out of sample for the models and the thresholds', start: '2016-01-04', end: '2018-12-31', total_return: 0, sharpe: null, max_drawdown: 0, n_trades: 0, benchmark_total_return: 0.3 },
      { period: 'validation', role: 'thresholds were chosen here: in sample for the thresholds', start: '2019-01-02', end: '2020-12-31', total_return: 0, sharpe: null, max_drawdown: 0, n_trades: 0, benchmark_total_return: 0.5 },
    ], model_version: 'logreg-test', data_snapshot_sha256: 'db51056fabcdef', n_trials: 28 },
  benchmark_metrics: { total_return: 1.1, max_drawdown: -0.34, sharpe: 0.71 },
  equity_curve: [{ date: '2016-01-04', equity: 100000, benchmark_equity: 100000, drawdown: 0, exposure: 0 }],
}

describe('Backtesting', () => {
  it('compares simple fund rules in the fund currency and judges them by the interval', async () => {
    const rule = { final_value: 451_400, total_return: 3.514, cagr: 0.123, volatility: 0.15, sharpe: 0.88, max_drawdown: -0.363, trades: 1, invested: 1, costs: 150, gap: null, gap_low: null, gap_high: null }
    renderAt('/app/backtesting', { '/assets': ASSETS, '/backtests': [], '/funds': FUNDS, '/funds/NIFTYBEES.NS/backtest': {
      meta, symbol: 'NIFTYBEES.NS', follows: 'Nifty 50', currency: 'INR', includes_dividends: false, start: '2013-12-31', end: '2026-12-31', initial_capital: 100_000, cost_bps: 15,
      rules: [{ ...rule, rule: 'hold', label: 'Buy and hold' }, { ...rule, rule: 'sma200', label: 'Above 200-day average', gap: -0.047, gap_low: -0.103, gap_high: 0.017 },
        { ...rule, rule: 'cross', label: '50-day above 200-day average', gap: -0.069, gap_low: -0.12, gap_high: -0.02 }],
      dates: ['2013-12-31', '2026-12-31'], equity: { hold: [100_000, 451_400], sma200: [100_000, 246_200], cross: [100_000, 183_200] } } })
    const table = await screen.findByRole('table', { name: 'Fund strategy results' })
    expect(within(table).getAllByText('₹451,400')).toHaveLength(3)
    expect(within(table).getByText('No clear difference')).toBeInTheDocument()
    expect(within(table).getByText('Worse than holding')).toBeInTheDocument()
    expect(screen.getByText(/leave out nearly all dividends/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: '5 years' }))
    await waitFor(() => expect(vi.mocked(fetch).mock.calls.some((c) => String(c[0]).includes('/funds/NIFTYBEES.NS/backtest?years=5'))).toBe(true))
  })

  it('validates the form and starts a run', async () => {
    renderAt('/app/backtesting', { '/assets': ASSETS, '/backtests': [], 'POST /backtests': { run_id: 7, job_id: 3 }, '/backtests/7': RUN })
    const form = await screen.findByRole('form', { name: 'New backtest' })
    fireEvent.change(within(form).getByLabelText('End'), { target: { value: '2016-06-01' } })
    expect(within(form).getByText(/at least one year/)).toBeInTheDocument()
    expect(within(form).getByRole('button', { name: 'Run backtest' })).toBeDisabled()
    fireEvent.change(within(form).getByLabelText('End'), { target: { value: '2024-12-31' } })
    expect(within(form).getByText(/into the locked test period/)).toBeInTheDocument()
    fireEvent.change(within(form).getByLabelText('End'), { target: { value: '2022-06-30' } })
    expect(within(form).getByRole('button', { name: 'Run backtest' })).toBeEnabled()
    fireEvent.submit(form)
    expect(await screen.findByText('SPY 2016–2022')).toBeInTheDocument() // navigated to the run
    const post = (fetch as unknown as { mock: { calls: [string, RequestInit?][] } }).mock.calls.find((c) => c[1]?.method === 'POST')!
    const body = JSON.parse(String(post[1]!.body))
    expect(body).toMatchObject({ start: '2016-01-01', end: '2022-06-30', reliability_gate: true, allow_short: false })
  })

  it('reports a no-trade run plainly, with provenance', async () => {
    renderAt('/app/backtesting/7', { '/backtests': [], '/backtests/7': RUN, '/backtests/7/trades': { run_id: 7, page: 1, page_size: 25, total: 0, trades: [] } })
    expect(await screen.findByText(/No trades: all 1600 decisions were NO TRADE/)).toBeInTheDocument()
    expect(screen.getByText('COMPLETED')).toBeInTheDocument()
    expect(screen.getByText('db51056f')).toBeInTheDocument()
    expect(screen.getByText(/Reliability gate on/)).toBeInTheDocument()
    expect(screen.getByText(/No random baseline/)).toBeInTheDocument()
    const byPeriod = screen.getByRole('region', { name: 'Results by period' })
    expect(within(byPeriod).getAllByRole('row')).toHaveLength(3)
    expect(within(byPeriod).getByText('IN-SAMPLE')).toBeInTheDocument() // the validation years
  })

  it('shows why a run failed', async () => {
    renderAt('/app/backtesting/8', { '/backtests': [], '/backtests/8': { ...RUN, run_id: 8, status: 'failed', error: 'No walk-forward predictions for these symbols and dates.' } })
    expect(await screen.findByText('The run failed')).toBeInTheDocument()
    expect(screen.getByText(/No walk-forward predictions/)).toBeInTheDocument()
  })
})

describe('helpers', () => {
  it('formats and handles missing values', () => {
    expect(pct(0.0123, 2, true)).toBe('+1.23%')
    expect(pct(null)).toBe('–')
    expect(price(43210.5)).toBe('43,211')
    expect(price(0.12345)).toBe('0.1235')
    expect(yearsBefore('2026-12-18', 1)).toBe('2025-12-18')
  })

  it('maps URLs to their workspace for breadcrumbs', () => {
    expect(pageFor('/app')?.title).toBe('Overview')
    expect(pageFor('/app/assets/BTC-USD')?.title).toBe('Asset Research')
    expect(pageFor('/app/decisions')?.title).toBe('Decision Intelligence')
    expect(pageFor('/nowhere')).toBeUndefined()
  })
})
