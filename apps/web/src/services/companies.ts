import { api } from './api'
import type { ApiResponse, Company, TallyVersion } from '../types'

export const companiesService = {
  list() {
    return api.get<ApiResponse<Company[]>>('/companies').then((r) => r.data.data ?? [])
  },
  create(payload: { name: string; tally_version: TallyVersion }) {
    return api.post<ApiResponse<Company>>('/companies', payload).then((r) => r.data.data)
  },
  update(id: string, payload: Partial<{ name: string; tally_version: TallyVersion }>) {
    return api.patch<ApiResponse<Company>>(`/companies/${id}`, payload).then((r) => r.data.data)
  },
  remove(id: string) {
    return api.delete<ApiResponse<{ deleted: string }>>(`/companies/${id}`).then((r) => r.data.data)
  },
}
