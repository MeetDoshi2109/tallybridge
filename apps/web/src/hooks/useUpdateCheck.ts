import { useQuery } from '@tanstack/react-query'
import { updatesService } from '../services/updates'

/**
 * Checks whether a newer build is available on GitHub.
 * Re-checks every 30 minutes; failures are non-fatal (the UI simply shows that
 * the check could not be completed).
 */
export function useUpdateCheck(enabled = true) {
  return useQuery({
    queryKey: ['update-check'],
    queryFn: updatesService.check,
    refetchInterval: 30 * 60 * 1000,
    staleTime: 5 * 60 * 1000,
    retry: 0,
    enabled,
  })
}
