import axios from 'axios'

/**
 * Base Axios instance for the TallyBridge FastAPI backend.
 * Uses relative `/api/v1` by default (proxied in Vite dev, same-origin in production),
 * or VITE_API_URL when deployed with a separate backend host.
 */
export const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || '/api/v1',
  timeout: 30_000,
  headers: {
    'Content-Type': 'application/json',
  },
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('session_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const message =
      error.response?.data?.error?.message ??
      error.response?.data?.detail ??
      error.message ??
      'Unknown error'
    return Promise.reject(new Error(message))
  }
)
