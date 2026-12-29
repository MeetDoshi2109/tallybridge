import { api } from './api'

export interface Transaction {
  transaction_id: string
  source_type: string
  transaction_date: string
  value_date: string
  narration: string
  reference_number: string
  debit_amount: string
  credit_amount: string
  balance: string
  suggested_ledger: string | null
  confidence_score: number | null
  approval_status: 'PENDING' | 'APPROVED' | 'REJECTED'
}

export const transactionsService = {
  list(params?: Record<string, unknown>) {
    return api.get<{ success: boolean; data: Transaction[] }>('/transactions', { params })
  },

  update(id: string, payload: Partial<Transaction>) {
    return api.patch<{ success: boolean; data: Transaction }>(`/transactions/${id}`, payload)
  },

  bulkReview(ids: string[], action: 'APPROVE' | 'REJECT') {
    return api.post('/transactions/bulk-review', { transaction_ids: ids, action })
  },
}
