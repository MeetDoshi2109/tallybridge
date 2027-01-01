import { useQuery } from '@tanstack/react-query'
import { api } from '../services/api'
import type { ApiResponse, BuildInfo, DashboardStats } from '../types'

interface HealthPayload {
  status: string
  version: string
  build: BuildInfo
  port: number
  stats: DashboardStats
}

export function useEngineStatus(companyId?: string) {
  const { data, isError, isLoading } = useQuery({
    queryKey: ['engine-status', companyId],
    queryFn: () =>
      api
        .get<ApiResponse<HealthPayload>>('/health', {
          params: companyId ? { company_id: companyId } : undefined,
        })
        .then((r) => r.data.data),
    refetchInterval: 10_000,
    retry: 1,
  })

  const status: 'running' | 'starting' | 'error' = isError
    ? 'error'
    : isLoading
    ? 'starting'
    : data?.status === 'ok'
    ? 'running'
    : 'starting'

  return { status, stats: data?.stats, version: data?.version, build: data?.build }
}
