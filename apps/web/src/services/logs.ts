import { api } from './api'
import type { ApiResponse } from '../types'

export interface ErrorLogEntry {
  id: string
  level: 'ERROR' | 'WARNING' | 'INFO'
  source: string
  message: string
  detail: string | null
  created_at: string
}

export const logsService = {
  list(params?: { level?: string; source?: string; limit?: number }) {
    return api
      .get<ApiResponse<ErrorLogEntry[]>>('/logs', { params })
      .then((r) => r.data.data)
  },

  clear() {
    return api.delete<ApiResponse<{ cleared: boolean }>>('/logs').then((r) => r.data.data)
  },
}
