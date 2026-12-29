import { api } from './api'

export interface UploadedFile {
  file_id: string
  filename: string
  file_type: string
  source_type: string
  status: string
  created_at: string
}

export const filesService = {
  upload(companyId: string, file: File, sourceType: string) {
    const form = new FormData()
    form.append('file', file)
    form.append('company_id', companyId)
    form.append('source_type', sourceType)
    return api.post<{ success: boolean; file_id: string; status: string }>('/files/upload', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  list(companyId: string) {
    return api.get<{ success: boolean; data: UploadedFile[] }>('/files', {
      params: { company_id: companyId },
    })
  },

  get(fileId: string) {
    return api.get<{ success: boolean; data: UploadedFile }>(`/files/${fileId}`)
  },

  process(fileId: string, options?: { ocr_enabled?: boolean; parser_mode?: string }) {
    return api.post<{ job_id: string; status: string }>(`/files/${fileId}/process`, {
      parser_mode: 'AUTO',
      ocr_enabled: false,
      duplicate_check: true,
      ...options,
    })
  },
}
