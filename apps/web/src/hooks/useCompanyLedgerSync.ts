import { useEffect, useRef } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api } from '../services/api'
import type { Company } from '../types'

/**
 * Pull the full chart of accounts for the active company out of Tally whenever
 * the user connects, syncs, or switches companies.
 *
 * Every bank account (used for statement selection) and every ledger option
 * shown across the app is derived from this list, so swapping company keeps the
 * pickers in step with the company that is actually open in Tally.
 */
export function useCompanyLedgerSync(company: Company | null | undefined) {
  const queryClient = useQueryClient()
  // Guards against duplicate syncs for the same company (e.g. React StrictMode),
  // while still re-syncing every time the active company actually changes.
  const lastSyncedRef = useRef<string | null>(null)

  useEffect(() => {
    if (!company) return
    if (lastSyncedRef.current === company.id) return
    lastSyncedRef.current = company.id

    api
      .post('/ledgers/sync', { company_id: company.id, tally_version: company.tally_version })
      .then((res) => {
        if (res.data?.success !== false) {
          queryClient.invalidateQueries({ queryKey: ['ledgers'] })
        }
      })
      .catch(() => {
        // Tally may not be reachable yet — the manual "Sync from Tally" button reports errors.
      })
  }, [company, queryClient])
}
