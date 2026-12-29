import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import type { Company } from '../types'

interface AppState {
  activeCompany: Company | null
  setActiveCompany: (company: Company | null) => void

  sidebarOpen: boolean
  setSidebarOpen: (open: boolean) => void
}

export const useAppStore = create<AppState>()(
  persist(
    (set) => ({
      activeCompany: null,
      setActiveCompany: (company) => set({ activeCompany: company }),

      sidebarOpen: false,
      setSidebarOpen: (open) => set({ sidebarOpen: open }),
    }),
    {
      name: 'tallybridge-web-app',
      partialize: (state) => ({ activeCompany: state.activeCompany }),
    }
  )
)
