import { api } from './api'

export interface VoucherEntry {
  ledger: string
  debit: string
  credit: string
}

export interface Voucher {
  voucher_id: string
  company_id: string
  voucher_type: string
  voucher_date: string
  narration: string
  entries: VoucherEntry[]
  approval_status: 'PENDING' | 'APPROVED' | 'REJECTED'
  import_status: 'PENDING' | 'IMPORTED' | 'FAILED'
}

export const vouchersService = {
  generate(companyId: string, transactionIds: string[]) {
    return api.post<{ success: boolean; generated_count: number; pending_approval: number }>(
      '/vouchers/generate',
      { company_id: companyId, transaction_ids: transactionIds, voucher_mode: 'AUTO', require_approval: true }
    )
  },

  list(params?: Record<string, unknown>) {
    return api.get<{ success: boolean; data: Voucher[] }>('/vouchers', { params })
  },

  update(id: string, payload: Partial<Voucher>) {
    return api.patch<{ success: boolean; data: Voucher }>(`/vouchers/${id}`, payload)
  },

  approve(id: string) {
    return api.post<{ success: boolean }>(`/vouchers/${id}/approve`)
  },

  importToTally(companyId: string, voucherIds: string[], tallyVersion: string, dryRun = false) {
    return api.post<{ import_batch_id: string; status: string; submitted_count: number }>(
      '/tally/import',
      { company_id: companyId, voucher_ids: voucherIds, tally_version: tallyVersion, format: 'XML', dry_run: dryRun }
    )
  },
}
