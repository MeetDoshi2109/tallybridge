import { useQuery } from '@tanstack/react-query'
import { api } from '../services/api'

export function useEngineStatus() {
  const { data, isError } = useQuery({
    queryKey: ['engine-status'],
    queryFn: () => api.get('/health').then((r) => r.data),
    refetchInterval: 5000,
    retry: false,
  })

  const status: 'running' | 'starting' | 'stopped' | 'error' = isError
    ? 'error'
    : data?.status === 'ok'
    ? 'running'
    : 'starting'

  return { status }
}
