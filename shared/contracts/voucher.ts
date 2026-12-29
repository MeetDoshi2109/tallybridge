/**
 * Standard voucher object contract.
 * Common shape produced by the voucher engine and consumed by Tally adapters.
 */
export type VoucherType =
  | 'Payment' | 'Receipt' | 'Contra' | 'Journal'
  | 'Purchase' | 'Sales' | 'DebitNote' | 'CreditNote'

export interface VoucherEntry {
  ledger: string
  debit:  string   // decimal string
  credit: string
}

export interface StandardVoucher {
  voucher_id:      string
  company_id:      string
  voucher_type:    VoucherType
  voucher_date:    string
  narration:       string
  entries:         VoucherEntry[]
  approval_status: 'PENDING' | 'APPROVED' | 'REJECTED'
  import_status:   'PENDING' | 'IMPORTED' | 'FAILED' | 'PARTIAL'
}
