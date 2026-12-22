import { useQuery } from '@tanstack/react-query'

import { api } from '../services/endpoints'

export type { Health } from '../services/endpoints'

export function useHealth() {
  return useQuery({
    queryKey: ['health'],
    queryFn: api.health,
    refetchInterval: 30_000,
  })
}
