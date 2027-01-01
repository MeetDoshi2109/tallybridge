import { api } from './api'
import type { ApiResponse } from '../types'

export interface Transaction {
  transaction_id: string
  file_id: string
  source_type: string
  transaction_date: string
  value_date: string | null
  narration: string
  narration_cleaned: string | null
  payment_mode: string
  voucher_type: string
  reference_number: string | null
  debit_amount: string
  credit_amount: string
  balance: string
  suggested_ledger: string | null
  approved_ledger: string | null
  confidence_score: number | null
  approval_status: 'PENDING' | 'APPROVED' | 'REJECTED'
  bank_name: string | null
  account_number: string | null
  bank_ledger: string | null
}

export interface PartyGroup {
  group_name: string
  count: number
  total_debit: string
  total_credit: string
  suggested_ledger: string
  voucher_type: string
  payment_mode: string
  transaction_ids: string[]
}

export const transactionsService = {
  list(params?: Record<string, string | undefined>) {
    return api
      .get<ApiResponse<Transaction[]>>('/transactions', { params })
      .then((r) => r.data.data ?? [])
  },

  update(id: string, payload: Partial<Transaction>) {
    return api
      .patch<ApiResponse<Transaction>>(`/transactions/${id}`, payload)
      .then((r) => r.data.data)
  },

  remove(id: string) {
    return api.delete<ApiResponse<{ deleted: string }>>(`/transactions/${id}`).then((r) => r.data.data)
  },

  bulkReview(ids: string[], action: 'APPROVE' | 'REJECT') {
    return api
      .post<ApiResponse<{ updated: number; status: string }>>('/transactions/bulk-review', {
        transaction_ids: ids,
        action,
      })
      .then((r) => r.data.data)
  },

  bulkAssignLedger(
    ids: string[],
    ledgerName: string,
    opts?: { companyId?: string; rememberRule?: boolean; rulePattern?: string }
  ) {
    return api
      .post<ApiResponse<{ updated: number; ledger_name: string; rule_created?: boolean }>>(
        '/transactions/bulk-assign-ledger',
        {
          transaction_ids: ids,
          ledger_name: ledgerName,
          company_id: opts?.companyId,
          remember_rule: opts?.rememberRule ?? false,
          rule_pattern: opts?.rulePattern,
        }
      )
      .then((r) => r.data.data)
  },

  partySummary(companyId?: string, fileId?: string) {
    const params: Record<string, string> = {}
    if (companyId) params.company_id = companyId
    if (fileId) params.file_id = fileId
    return api
      .get<ApiResponse<PartyGroup[]>>('/transactions/party-summary', {
        params: Object.keys(params).length ? params : undefined,
      })
      .then((r) => r.data.data ?? [])
  },

  approveAndGenerate(companyId: string, transactionIds?: string[]) {
    return api
      .post<
        ApiResponse<{
          approved_count: number
          generated_count: number
          skipped_count: number
          failed_count: number
        }>
      >('/transactions/approve-and-generate', {
        company_id: companyId,
        transaction_ids: transactionIds ?? [],
      })
      .then((r) => r.data.data)
  },

  autoClassify(companyId?: string, overwriteApproved = false) {
    return api
      .post<ApiResponse<{ updated: number; rules_applied: number }>>('/transactions/auto-classify', {
        company_id: companyId,
        overwrite_approved: overwriteApproved,
      })
      .then((r) => r.data.data)
  },

  async exportFile(format: 'csv' | 'excel' | 'pdf' | 'json', companyId?: string) {
    const res = await api.get(`/transactions/export-${format}`, {
      params: companyId ? { company_id: companyId } : undefined,
      responseType: 'blob',
    })
    const contentType = String(res.headers['content-type'] || '')
    if (format !== 'json' && contentType.includes('application/json')) {
      const text = await (res.data as Blob).text()
      let message = 'Export failed'
      try {
        const parsed = JSON.parse(text)
        message = parsed?.error?.message ?? parsed?.detail ?? message
      } catch {
        /* keep default message */
      }
      throw new Error(message)
    }
    const meta = {
      csv: { type: 'text/csv;charset=utf-8;', ext: 'csv' },
      excel: { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', ext: 'xlsx' },
      pdf: { type: 'application/pdf', ext: 'pdf' },
      json: { type: 'application/json', ext: 'json' },
    }[format]
    const url = window.URL.createObjectURL(new Blob([res.data], { type: meta.type }))
    const a = document.createElement('a')
    a.href = url
    a.download = `tallybridge_transactions.${meta.ext}`
    document.body.appendChild(a)
    a.click()
    a.remove()
    window.URL.revokeObjectURL(url)
  },
}
