/**
 * Typed calls for every backend endpoint built so far. Types come from src/types/api.d.ts,
 * generated from the backend's OpenAPI schema (`npm run gen:api`), so a backend change that
 * breaks the frontend shows up as a type error.
 */
import type { components } from '../types/api'

import { apiFetch } from './apiClient'

type S = components['schemas']
export type Health = S['HealthOut']
export type Asset = S['AssetOut']
export type Ohlcv = S['OhlcvOut']
export type Indicators = S['IndicatorsOut']
export type DataQuality = S['DataQualityOut']
export type Anomalies = S['AnomaliesOut']
export type AnomalyScan = S['ScanOut']
export type Alert = S['AlertOut']
export type Prediction = S['PredictionOut']
export type Signal = S['SignalOut']
export type Signals = S['SignalsOut']
export type Risk = S['RiskOut']
export type PortfolioIn = S['PortfolioIn']
export type Portfolio = S['PortfolioOut']
export type ModelVersion = S['ModelVersionOut']
export type ModelDetail = S['ModelDetailOut']
export type Job = S['JobOut']
export type Decision = Signal['decision']
export type BacktestRequest = S['BacktestRequest']
export type BacktestSummary = S['BacktestSummary']
export type BacktestResult = S['BacktestResult']
export type Trades = S['TradesOut']
export type PredictionHistory = S['PredictionHistoryOut']
export type ModelEvaluation = S['ModelEvaluationOut']
export type Overview = S['OverviewOut']
export type Indices = S['IndicesOut']
export type IndexSummary = S['IndexSummary']
export type IndexAlert = S['IndexAlert']
export type IndexAlerts = S['IndexAlertsOut']
export type IndexComparison = S['IndexComparisonOut']
export type Funds = S['FundsOut']
export type FundBacktest = S['FundBacktestOut']
export type Volatility = S['VolatilityOut']
export type Diary = S['DiaryOut']
export type Currencies = S['CurrenciesOut']
export type LayerScores = S['LayerScores']

type Query = Record<string, string | number | boolean | null | undefined>

/** "?a=1&b=x" from the defined values only. */
export function qs(params: Query = {}): string {
  const entries = Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== '')
  if (!entries.length) return ''
  return '?' + new URLSearchParams(entries.map(([k, v]) => [k, String(v)])).toString()
}

const sym = (s: string) => encodeURIComponent(s.trim().toUpperCase())

export const api = {
  health: () => apiFetch<Health>('/health'),
  assets: (q?: { type?: Asset['asset_type']; active?: boolean }) => apiFetch<Asset[]>(`/assets${qs(q)}`),
  addAsset: (symbol: string, asset_type?: Asset['asset_type']) =>
    apiFetch<Asset>('/assets', { method: 'POST', body: JSON.stringify({ symbol, asset_type }) }),
  ingest: (symbols: string[], start: string, end?: string) =>
    apiFetch<{ job_id: number }>('/data/ingest', { method: 'POST', body: JSON.stringify({ symbols, start, end }) }),
  job: (id: number) => apiFetch<Job>(`/jobs/${id}`),
  dataQuality: (symbol: string) => apiFetch<DataQuality>(`/data/quality/${sym(symbol)}`),
  ohlcv: (symbol: string, q?: { start?: string; end?: string; limit?: number }) =>
    apiFetch<Ohlcv>(`/market/${sym(symbol)}/ohlcv${qs(q)}`),
  funds: () => apiFetch<Funds>('/funds'),
  fundBacktest: (symbol: string, years?: number) => apiFetch<FundBacktest>(`/funds/${sym(symbol)}/backtest${qs({ years })}`),
  volatility: () => apiFetch<Volatility>('/volatility'),
  diary: () => apiFetch<Diary>('/diary'),
  currencies: () => apiFetch<Currencies>('/currencies'),
  indices: () => apiFetch<Indices>('/indices'),
  indexAlerts: (q?: { symbol?: string; min_level?: 'unusual' | 'extreme'; lookback_days?: number }) =>
    apiFetch<IndexAlerts>(`/indices/alerts${qs(q)}`),
  compareIndices: (symbols: string[], years?: number, currency?: string) =>
    apiFetch<IndexComparison>(`/indices/compare${qs({ symbols: symbols.join(','), years, currency })}`),
  indicators: (symbol: string, q?: { start?: string; end?: string; indicators?: string }) =>
    apiFetch<Indicators>(`/analysis/${sym(symbol)}/indicators${qs(q)}`),
  anomalies: (symbol: string, q?: { start?: string; end?: string; min_score?: number }) =>
    apiFetch<Anomalies>(`/anomalies/${sym(symbol)}${qs(q)}`),
  anomalyScan: (q?: { min_category?: 'low' | 'moderate' | 'high' | 'critical'; lookback_days?: number }) =>
    apiFetch<AnomalyScan>(`/anomalies/scan${qs(q)}`),
  prediction: (symbol: string, q?: { horizon?: number; as_of?: string }) =>
    apiFetch<Prediction>(`/predictions/${sym(symbol)}${qs(q)}`),
  signal: (
    symbol: string,
    q?: { as_of?: string; theta_buy?: number; theta_sell?: number; delta?: number; rho_min?: number; sas_veto?: number },
  ) => apiFetch<Signal>(`/signals/${sym(symbol)}${qs(q)}`),
  signals: (decision?: Decision) => apiFetch<Signals>(`/signals${qs({ decision })}`),
  risk: (symbol: string, q?: { equity?: number; risk_per_trade?: number; k_sl?: number; k_tp?: number }) =>
    apiFetch<Risk>(`/risk/${sym(symbol)}${qs(q)}`),
  portfolio: (body: PortfolioIn) =>
    apiFetch<Portfolio>('/risk/portfolio', { method: 'POST', body: JSON.stringify(body) }),
  predictionHistory: (symbol: string, start?: string, end?: string) =>
    apiFetch<PredictionHistory>(`/predictions/${sym(symbol)}/history${qs({ start, end })}`),
  createBacktest: (body: BacktestRequest) =>
    apiFetch<{ run_id: number; job_id: number }>('/backtests', { method: 'POST', body: JSON.stringify(body) }),
  backtests: (limit = 50) => apiFetch<BacktestSummary[]>(`/backtests${qs({ limit })}`),
  backtest: (id: number) => apiFetch<BacktestResult>(`/backtests/${id}`),
  backtestTrades: (id: number, page = 1, pageSize = 100) =>
    apiFetch<Trades>(`/backtests/${id}/trades${qs({ page, page_size: pageSize })}`),
  overview: (q?: { alert_days?: number; top?: number }) => apiFetch<Overview>(`/overview${qs(q)}`),
  models: () => apiFetch<ModelVersion[]>('/models'),
  model: (version: string) => apiFetch<ModelDetail>(`/models/${encodeURIComponent(version)}`),
  modelEvaluation: (version: string) =>
    apiFetch<ModelEvaluation>(`/models/${encodeURIComponent(version)}/evaluation`),
}
