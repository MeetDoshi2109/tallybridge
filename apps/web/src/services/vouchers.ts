import { api } from './api'
import type { ApiResponse } from '../types'

export interface VoucherEntry {
  ledger: string
  debit: string
  credit: string
}

export interface Voucher {
  voucher_id: string
  company_id: string
  file_id: string | null
  voucher_type: string
  voucher_date: string
  narration: string | null
  entries: VoucherEntry[]
  approval_status: 'PENDING' | 'APPROVED' | 'REJECTED'
  import_status: 'PENDING' | 'IMPORTED' | 'FAILED' | 'PARTIAL'
  import_batch_id?: string | null
  confidence_score?: number | null
  is_balanced: boolean
  total_amount: string
}

export const vouchersService = {
  generate(companyId: string, transactionIds: string[]) {
    return api
      .post<
        ApiResponse<{
          generated_count: number
          pending_approval: number
          skipped_count: number
          failed_count: number
        }>
      >('/vouchers/generate', {
        company_id: companyId,
        transaction_ids: transactionIds,
        voucher_mode: 'AUTO',
        require_approval: true,
      })
      .then((r) => r.data.data)
  },

  list(params?: Record<string, string | undefined>) {
    return api.get<ApiResponse<Voucher[]>>('/vouchers', { params }).then((r) => r.data.data ?? [])
  },

  update(id: string, payload: Partial<Voucher>) {
    return api.patch<ApiResponse<Voucher>>(`/vouchers/${id}`, payload).then((r) => r.data.data)
  },

  remove(id: string) {
    return api.delete<ApiResponse<{ deleted: string }>>(`/vouchers/${id}`).then((r) => r.data.data)
  },

  approve(id: string) {
    return api.post<ApiResponse<{ voucher_id: string; approval_status: string }>>(`/vouchers/${id}/approve`).then((r) => r.data.data)
  },

  reject(id: string) {
    return api.post<ApiResponse<{ voucher_id: string; approval_status: string }>>(`/vouchers/${id}/reject`).then((r) => r.data.data)
  },

  bulkApprove(ids: string[]) {
    return api.post<ApiResponse<{ updated: number }>>('/vouchers/bulk-approve', { voucher_ids: ids }).then((r) => r.data.data)
  },

  /**
   * Push approved vouchers to Tally. Vouchers are pushed one-by-one on the
   * backend, so a large batch can take well over the default 30s — use a long
   * per-request timeout and let the UI show progress instead.
   */
  importToTally(companyId: string, voucherIds: string[], tallyVersion: string, dryRun = false) {
    return api
      .post<
        ApiResponse<{
          import_batch_id: string
          status: string
          submitted_count: number
          skipped_count: number
          imported_count: number
          failed_count: number
          errors?: string[]
          results?: { voucher_id: string; status: string }[]
        }>
      >(
        '/tally/import',
        {
          company_id: companyId,
          voucher_ids: voucherIds,
          tally_version: tallyVersion,
          format: 'XML',
          dry_run: dryRun,
        },
        { timeout: 10 * 60_000 }
      )
      .then((r) => r.data.data)
  },

  /**
   * Ask the backend whether any of these vouchers already exist in Tally
   * (same date, same party, same amount) so the user can be warned before a
   * push creates an obvious duplicate.
   */
  checkDuplicates(companyId: string, voucherIds: string[], tallyVersion: string) {
    return api
      .post<
        ApiResponse<{
          duplicate_ids: string[]
          details: Record<string, string>
          count: number
          checked: boolean
        }>
      >(
        '/tally/check-duplicates',
        { company_id: companyId, voucher_ids: voucherIds, tally_version: tallyVersion },
        { timeout: 10 * 60_000 }
      )
      .then((r) => r.data.data)
  },

  /**
   * Undo a push: ask Tally to remove the given vouchers and reset their local
   * status back to PENDING so they can be corrected and re-pushed.
   */
  revertFromTally(companyId: string, voucherIds: string[], tallyVersion: string) {
    return api
      .post<
        ApiResponse<{
          reverted_count: number
          failed_count: number
          submitted_count: number
          errors?: string[]
        }>
      >(
        '/tally/revert',
        { company_id: companyId, voucher_ids: voucherIds, tally_version: tallyVersion },
        { timeout: 10 * 60_000 }
      )
      .then((r) => r.data.data)
  },

  async downloadXml(companyId: string, voucherIds: string[], tallyVersion: string, includeMasters = true) {
    const res = await api.post(
      '/tally/export-xml',
      { company_id: companyId, voucher_ids: voucherIds, tally_version: tallyVersion, include_masters: includeMasters },
      { responseType: 'blob' }
    )
    const url = window.URL.createObjectURL(new Blob([res.data], { type: 'application/xml' }))
    const a = document.createElement('a')
    a.href = url
    a.download = `tallybridge_${tallyVersion.toLowerCase()}_vouchers.xml`
    document.body.appendChild(a)
    a.click()
    a.remove()
    window.URL.revokeObjectURL(url)
  },

  async exportFile(format: 'csv' | 'excel' | 'pdf' | 'json', companyId?: string) {
    const res = await api.get(`/vouchers/export-${format}`, {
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
    a.download = `tallybridge_vouchers.${meta.ext}`
    document.body.appendChild(a)
    a.click()
    a.remove()
    window.URL.revokeObjectURL(url)
  },
}
