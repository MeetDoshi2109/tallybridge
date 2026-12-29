/**
 * Standard API response envelope used by all TallyBridge endpoints.
 * TypeScript definition shared between desktop services and any future clients.
 */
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
