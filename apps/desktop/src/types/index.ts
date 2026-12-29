// Re-export all shared types used across the React app

export type ApprovalStatus = 'PENDING' | 'APPROVED' | 'REJECTED'
export type ImportStatus   = 'PENDING' | 'IMPORTED' | 'FAILED' | 'PARTIAL'
export type SourceType     = 'BANK_STATEMENT' | 'EXCEL_ACCOUNTING'
export type VoucherType    = 'Payment' | 'Receipt' | 'Contra' | 'Journal' | 'Purchase' | 'Sales' | 'DebitNote' | 'CreditNote'
export type TallyVersion   = 'PRIME' | 'ERP9'
export type FileType       = 'PDF' | 'XLSX' | 'XLS' | 'CSV'

export interface ApiResponse<T> {
  success: boolean
  data: T | null
  error: { code: string; message: string } | null
  request_id: string
}

export interface PaginatedResponse<T> extends ApiResponse<T[]> {
  total: number
  page: number
  page_size: number
}
