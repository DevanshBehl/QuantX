/** React Query hooks over `api`. Query keys start with the endpoint name. */
import { useQueries, useQuery } from '@tanstack/react-query'

import { api, type Decision } from '../services/endpoints'

const MINUTE = 60_000

export const useAssets = () => useQuery({ queryKey: ['assets'], queryFn: () => api.assets(), staleTime: 5 * MINUTE })

export const useOhlcv = (symbol: string, start?: string, end?: string) =>
  useQuery({ queryKey: ['ohlcv', symbol, start, end], queryFn: () => api.ohlcv(symbol, { start, end }), enabled: !!symbol })

export const useIndicators = (symbol: string, start?: string, end?: string) =>
  useQuery({
    queryKey: ['indicators', symbol, start, end],
    queryFn: () => api.indicators(symbol, { start, end }),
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

export const useRisk = (symbol: string, equity = 100_000) =>
  useQuery({ queryKey: ['risk', symbol, equity], queryFn: () => api.risk(symbol, { equity }), enabled: !!symbol })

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
