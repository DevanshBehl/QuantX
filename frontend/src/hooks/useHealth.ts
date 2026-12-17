import { useQuery } from '@tanstack/react-query'

import { apiFetch } from '../services/apiClient'

// Hand-written until `npm run gen:api` generates src/types/api.d.ts from the backend's OpenAPI.
export interface Health {
  status: 'ok' | 'degraded'
  db: 'ok' | 'error'
  active_model_version: string | null
  data_as_of: string | null
  version: string
}

export function useHealth() {
  return useQuery({
    queryKey: ['health'],
    queryFn: () => apiFetch<Health>('/health'),
    refetchInterval: 30_000,
  })
}
