/** React Query hooks over `api`. Query keys start with the endpoint name. */
import { keepPreviousData, useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Asset, type BacktestRequest, type Decision, type PortfolioIn } from '../services/endpoints'

const MINUTE = 60_000

const inPool = (assets: Asset[]) => assets.filter((a) => a.group === 'pool')
const tradable = (assets: Asset[]) => assets.filter((a) => a.group !== 'index')

/** The assets the main models cover: no indices, and no funds listed outside the US. */
export const useAssets = () =>
  useQuery({ queryKey: ['assets'], queryFn: () => api.assets(), staleTime: 5 * MINUTE, select: inPool })

/** Everything that can be bought, including funds listed outside the US (risk needs no model). */
export const useTradableAssets = () =>
  useQuery({ queryKey: ['assets'], queryFn: () => api.assets(), staleTime: 5 * MINUTE, select: tradable })

export const useFunds = () => useQuery({ queryKey: ['funds'], queryFn: () => api.funds(), staleTime: 5 * MINUTE })

export const useIndices = () => useQuery({ queryKey: ['indices'], queryFn: () => api.indices(), staleTime: 5 * MINUTE })

export const useFundBacktest = (symbol: string, years?: number) =>
  useQuery({
    queryKey: ['fundBacktest', symbol, years],
    queryFn: () => api.fundBacktest(symbol, years),
    enabled: !!symbol,
    staleTime: 5 * MINUTE,
    placeholderData: keepPreviousData,
  })

export const useIndexAlerts = (q: { symbol?: string; min_level?: 'unusual' | 'extreme'; lookback_days?: number }) =>
  useQuery({ queryKey: ['indexAlerts', q], queryFn: () => api.indexAlerts(q), staleTime: 5 * MINUTE })

export const useVolatility = () => useQuery({ queryKey: ['volatility'], queryFn: () => api.volatility(), staleTime: 5 * MINUTE })

export const useDiary = () => useQuery({ queryKey: ['diary'], queryFn: () => api.diary(), staleTime: 5 * MINUTE })

export const useCurrencies = () => useQuery({ queryKey: ['currencies'], queryFn: () => api.currencies(), staleTime: 5 * MINUTE })

export const useIndexComparison = (symbols: string[], years?: number, currency?: string) =>
  useQuery({
    queryKey: ['indexComparison', symbols, years, currency],
    queryFn: () => api.compareIndices(symbols, years, currency),
    enabled: symbols.length > 0,
    staleTime: 5 * MINUTE,
    placeholderData: keepPreviousData, // no flicker while toggling an index
  })

export const useOhlcv = (symbol: string, start?: string, end?: string) =>
  useQuery({ queryKey: ['ohlcv', symbol, start, end], queryFn: () => api.ohlcv(symbol, { start, end }), enabled: !!symbol })

export const useIndicators = (symbol: string, start?: string, end?: string, groups?: string) =>
  useQuery({
    queryKey: ['indicators', symbol, start, end, groups],
    queryFn: () => api.indicators(symbol, { start, end, indicators: groups }),
    enabled: !!symbol,
  })

export const useAnomalies = (symbol: string, start?: string, end?: string) =>
  useQuery({
    queryKey: ['anomalies', symbol, start, end],
    queryFn: () => api.anomalies(symbol, { start, end }),
    enabled: !!symbol,
  })

export const useAnomalyScan = (minCategory: 'low' | 'moderate' | 'high' | 'critical' = 'moderate', lookbackDays = 30) =>
  useQuery({
    queryKey: ['anomalyScan', minCategory, lookbackDays],
    queryFn: () => api.anomalyScan({ min_category: minCategory, lookback_days: lookbackDays }),
  })

export const usePrediction = (symbol: string) =>
  useQuery({ queryKey: ['prediction', symbol], queryFn: () => api.prediction(symbol), enabled: !!symbol })

export type ThresholdOverrides = Partial<Record<'theta_buy' | 'theta_sell' | 'delta' | 'rho_min' | 'sas_veto', number>>

export const useSignal = (symbol: string, overrides: ThresholdOverrides = {}) =>
  useQuery({
    queryKey: ['signal', symbol, overrides],
    queryFn: () => api.signal(symbol, overrides),
    enabled: !!symbol,
  })

export const useSignals = (decision?: Decision) =>
  useQuery({ queryKey: ['signals', decision], queryFn: () => api.signals(decision) })

export interface RiskParams { equity?: number; risk_per_trade?: number; k_sl?: number; k_tp?: number }

export const useRisk = (symbol: string, params: RiskParams = {}) =>
  useQuery({ queryKey: ['risk', symbol, params], queryFn: () => api.risk(symbol, params), enabled: !!symbol })

export const usePortfolio = () => useMutation({ mutationFn: (body: PortfolioIn) => api.portfolio(body) })

export const useBacktests = () =>
  useQuery({
    queryKey: ['backtests'],
    queryFn: () => api.backtests(),
    // keep polling while any run is still queued or running
    refetchInterval: (q) => (q.state.data?.some((r) => r.status === 'queued' || r.status === 'running') ? 2000 : false),
  })

export const useBacktest = (id: number | undefined) =>
  useQuery({
    queryKey: ['backtest', id],
    queryFn: () => api.backtest(id!),
    enabled: id !== undefined,
    refetchInterval: (q) => (q.state.data && (q.state.data.status === 'queued' || q.state.data.status === 'running') ? 1500 : false),
  })

export const useBacktestTrades = (id: number | undefined, page: number, pageSize = 50) =>
  useQuery({
    queryKey: ['backtestTrades', id, page, pageSize],
    queryFn: () => api.backtestTrades(id!, page, pageSize),
    enabled: id !== undefined,
  })

export const useJob = (id: number | undefined) =>
  useQuery({
    queryKey: ['job', id],
    queryFn: () => api.job(id!),
    enabled: id !== undefined,
    refetchInterval: (q) => (q.state.data && (q.state.data.status === 'done' || q.state.data.status === 'failed') ? false : 1000),
  })

export function useCreateBacktest() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: BacktestRequest) => api.createBacktest(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['backtests'] }),
  })
}

export const useModels = () => useQuery({ queryKey: ['models'], queryFn: () => api.models(), staleTime: 5 * MINUTE })

export const useDataQuality = (symbol: string) =>
  useQuery({ queryKey: ['dataQuality', symbol], queryFn: () => api.dataQuality(symbol), enabled: !!symbol })

export const usePredictionHistory = (symbol: string, start?: string, end?: string) =>
  useQuery({
    queryKey: ['predictionHistory', symbol, start, end],
    queryFn: () => api.predictionHistory(symbol, start, end),
    enabled: !!symbol,
    staleTime: 10 * MINUTE,
  })

export const useModelEvaluation = (version: string | undefined) =>
  useQuery({
    queryKey: ['modelEvaluation', version],
    queryFn: () => api.modelEvaluation(version!),
    enabled: !!version,
    staleTime: 10 * MINUTE,
  })

export const useModelEvaluations = (versions: string[]) =>
  useQueries({
    queries: versions.map((v) => ({
      queryKey: ['modelEvaluation', v],
      queryFn: () => api.modelEvaluation(v),
      staleTime: 10 * MINUTE,
    })),
  })

export const useOverview = () => useQuery({ queryKey: ['overview'], queryFn: () => api.overview() })
