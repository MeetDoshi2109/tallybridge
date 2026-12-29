import { create } from 'zustand'
import { persist } from 'zustand/middleware'

interface Company {
  id: string
  name: string
  tally_version: 'PRIME' | 'ERP9'
}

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

      sidebarOpen: true,
      setSidebarOpen: (open) => set({ sidebarOpen: open }),
    }),
    { name: 'tallybridge-app' }
  )
)
