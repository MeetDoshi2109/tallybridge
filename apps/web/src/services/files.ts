import { api } from './api'
import type { ApiResponse } from '../types'

export interface UploadedFile {
  file_id: string
  company_id: string
  filename: string
  file_type: string
  source_type: string
  status: string
  bank_name: string | null
  account_number: string | null
  transaction_count: number
  progress?: number
  stage?: string | null
  error_message?: string | null
  created_at: string
}

export const filesService = {
  upload(companyId: string, file: File, sourceType: string) {
    const form = new FormData()
    form.append('file', file)
    form.append('company_id', companyId)
    form.append('source_type', sourceType)
    return api
      .post<ApiResponse<{ file_id: string; status: string; password_required: boolean; message: string }>>('/files/upload', form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      .then((r) => r.data.data)
  },

  list(companyId?: string) {
    return api
      .get<ApiResponse<UploadedFile[]>>('/files', { params: companyId ? { company_id: companyId } : undefined })
      .then((r) => r.data.data ?? [])
  },

  remove(fileId: string) {
    return api.delete<ApiResponse<{ deleted: string }>>(`/files/${fileId}`).then((r) => r.data.data)
  },

  process(fileId: string, options?: { ocr_enabled?: boolean; parser_mode?: string; duplicate_check?: boolean; password?: string }) {
    return api
      .post<ApiResponse<{ job_id: string; status: string }>>(`/files/${fileId}/process`, {
        parser_mode: 'AUTO',
        ocr_enabled: false,
        duplicate_check: true,
        ...options,
      })
      .then((r) => r.data.data)
  },

  async fetchSampleFile(bank: 'hdfc' | 'sbi'): Promise<File> {
    const res = await api.get(`/files/sample/${bank}`, { responseType: 'blob' })
    return new File([res.data], `${bank}_sample_statement.csv`, { type: 'text/csv' })
  },
}
