import { api } from './api'
import type { ApiResponse, UpdateCheck } from '../types'

export const updatesService = {
  /** Ask the backend to compare the installed build with the latest GitHub commit. */
  async check(): Promise<UpdateCheck> {
    const res = await api.get<ApiResponse<UpdateCheck>>('/updates/check')
    return res.data.data
  },
}
