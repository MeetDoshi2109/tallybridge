export type ApprovalStatus = 'PENDING' | 'APPROVED' | 'REJECTED'
export type ImportStatus   = 'PENDING' | 'IMPORTED' | 'FAILED' | 'PARTIAL'
export type SourceType     = 'BANK_STATEMENT' | 'EXCEL_ACCOUNTING'
export type VoucherType    = 'Payment' | 'Receipt' | 'Contra' | 'Journal' | 'Purchase' | 'Sales' | 'DebitNote' | 'CreditNote'
export type TallyVersion   = 'PRIME' | 'ERP9'
export type FileType       = 'PDF' | 'XLSX' | 'XLS' | 'CSV'

export interface Company {
  id: string
  name: string
  company_name?: string
  tally_version: TallyVersion
  created_at?: string | null
}

export interface ApiResponse<T> {
  success: boolean
  data: T
  error: { code: string; message: string } | null
  request_id: string | null
}

export interface DashboardStats {
  total_files: number
  total_transactions: number
  pending_transactions: number
  approved_transactions: number
  rejected_transactions: number
  total_debit_paise: number
  total_credit_paise: number
  pending_vouchers: number
  approved_vouchers: number
  imported_vouchers: number
  total_ledgers: number
  total_rules: number
}
