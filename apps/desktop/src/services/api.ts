import axios from 'axios'

/**
 * Base Axios instance for the local FastAPI engine.
 * Always bound to 127.0.0.1 — never exposed externally.
 */
export const api = axios.create({
  baseURL: 'http://127.0.0.1:8765/api/v1',
  timeout: 30_000,
  headers: {
    'Content-Type': 'application/json',
  },
})

// Attach session token from localStorage if present
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('session_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// Normalise error responses
api.interceptors.response.use(
  (response) => response,
  (error) => {
    const message =
      error.response?.data?.error?.message ?? error.message ?? 'Unknown error'
    return Promise.reject(new Error(message))
  }
)
