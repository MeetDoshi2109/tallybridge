/**
 * Standard transaction object contract.
 * Produced by both the bank statement parser and the Excel importer.
 * The accounting engine never reads the original source format — only this shape.
 */
export interface StandardTransaction {
  transaction_id:   string
  source_type:      'BANK_STATEMENT' | 'EXCEL_ACCOUNTING'
  transaction_date: string   // ISO 8601 — YYYY-MM-DD
  value_date:       string
  narration:        string   // original, never overwritten
  reference_number: string
  debit_amount:     string   // decimal string e.g. "1200.00"
  credit_amount:    string
  balance:          string
  suggested_ledger: string | null
  confidence_score: number | null
  approval_status:  'PENDING' | 'APPROVED' | 'REJECTED'
}
