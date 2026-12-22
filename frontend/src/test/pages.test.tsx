import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, within } from '@testing-library/react'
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
const ASSETS = [{ symbol: 'SPY', name: 'S&P 500 ETF', asset_type: 'etf', bars: 3000, first_date: '2014-01-02', last_date: '2026-12-18' }]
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
}

/** Fetch stub: the longest route key contained in the URL answers; anything else is offline. */
function renderAt(path: string, routes: Record<string, unknown>) {
  vi.stubGlobal('fetch', vi.fn((url: string) => {
    const key = Object.keys(routes).filter((k) => url.includes(k)).sort((a, b) => b.length - a.length)[0]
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
    fireEvent.click(screen.getByRole('button', { name: /Remove filter Decision: BUY/ }))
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
    expect(screen.getByRole('button', { name: '1Y' })).toHaveAttribute('aria-pressed', 'true')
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
    expect(within(evidence).getByText('Robust statistics (Layer 1)')).toBeInTheDocument()
    expect(within(evidence).getByText('R4 Rapid reversal')).toBeInTheDocument()
    expect(within(evidence).getAllByText('(fired)')).toHaveLength(2)
    expect(screen.queryByText(/confirmed manipulation/i)).toBeNull()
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
    expect(await screen.findByText('Expected calibration error ≤ 0.05')).toBeInTheDocument()
    expect(screen.getAllByRole('img', { name: 'failed' })).toHaveLength(2) // ECE and bands fail
    expect(screen.getAllByRole('img', { name: 'passed' })).toHaveLength(1) // beats climatology
    expect(screen.getByText(/UP bin 3/)).toBeInTheDocument()
    expect(screen.getByText('No walk-forward predictions for this asset.')).toBeInTheDocument()
    expect(screen.getByText('Sigmoid (Platt)', { selector: 'th' })).toBeInTheDocument()
    // LR vs climatology on the same holdout, and what the model leans on
    const comparison = screen.getByRole('region', { name: 'Model comparison' })
    expect(within(comparison).getByText('Climatology (training base rates)')).toBeInTheDocument()
    expect(within(comparison).getByText('1.1142')).toBeInTheDocument()
    const importance = screen.getByRole('region', { name: 'Feature importance' })
    expect(within(importance).getByText('hv_20')).toBeInTheDocument()
    expect(within(importance).getByText(/Mean \|coefficient\|/)).toBeInTheDocument()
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
    fireEvent.change(within(dialog).getByLabelText(/θ buy/), { target: { value: '0.3' } })
    fireEvent.click(within(dialog).getByRole('button', { name: 'Recompute decision' }))
    expect(await screen.findByText('Exploring thresholds.')).toBeInTheDocument()
    expect(screen.getByText(/theta_buy = 0.3/)).toBeInTheDocument()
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
    fireEvent.change(within(dialog).getByLabelText(/SAS veto/), { target: { value: '150' } })
    expect(within(dialog).getByRole('button', { name: 'Recompute decision' })).toBeDisabled()
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('draws the entry / stop / target ladder', async () => {
    renderAt('/app/decisions/SPY', { '/signals': SIGNALS, '/signals/SPY': signal('SPY', 'NO_TRADE', 0.4, 0.01, 10) })
    expect(await screen.findByRole('img', { name: 'Target 107.50, entry 100.00, stop 95.00' })).toBeInTheDocument()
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
