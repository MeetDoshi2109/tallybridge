import { QueryClient } from '@tanstack/react-query'

/**
 * Shared QueryClient instance.
 *
 * Kept in its own module (rather than created inside main.tsx) so non-React
 * code — e.g. the push-to-Tally controller — can update the cache directly and
 * keep the voucher table live even while the user is on another page.
 */
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 10_000,
    },
  },
})
