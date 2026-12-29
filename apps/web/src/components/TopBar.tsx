import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Building2, Menu, ChevronDown } from 'lucide-react'
import { clsx } from 'clsx'
import { useEngineStatus } from '../hooks/useEngineStatus'
import { companiesService } from '../services/companies'
import { useAppStore } from '../store/appStore'

const PAGE_TITLES: Record<string, string> = {
  '/dashboard': 'Executive Overview',
  '/import': 'Import Center',
  '/transactions': 'Transaction Workbench',
  '/ledger-mapping': 'Ledgers & Automation Rules',
  '/vouchers': 'Voucher Register',
  '/reconciliation': 'Bank Reconciliation',
  '/history': 'Tally Import Logs',
  '/settings': 'Workspace Settings',
  '/guide': 'Setup & Feature Guide',
  '/logs': 'Error Logs',
}

export default function TopBar() {
  const location = useLocation()
  const { activeCompany, setActiveCompany, setSidebarOpen } = useAppStore()
  const { status } = useEngineStatus(activeCompany?.id)

  const { data: companies = [] } = useQuery({
    queryKey: ['companies'],
    queryFn: companiesService.list,
  })

  useEffect(() => {
    if (companies.length === 0) return
    const exists = activeCompany && companies.some((c) => c.id === activeCompany.id)
    if (!exists) setActiveCompany(companies[0])
  }, [companies, activeCompany, setActiveCompany])

  const pageTitle = PAGE_TITLES[location.pathname] ?? 'TallyBridge'

  return (
    <header className="sticky top-0 z-30 flex h-16 shrink-0 items-center justify-between border-b border-slate-200/80 bg-white/85 px-4 backdrop-blur-md sm:px-6">
      <div className="flex items-center gap-3">
        <button
          onClick={() => setSidebarOpen(true)}
          className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden"
          aria-label="Open menu"
        >
          <Menu className="h-5 w-5" />
        </button>

        <div className="hidden items-center gap-2 sm:flex">
          <span className="text-xs font-medium text-slate-400">TallyBridge</span>
          <span className="text-slate-300">/</span>
          <span className="text-sm font-semibold tracking-tight text-slate-800">{pageTitle}</span>
        </div>
      </div>

      <div className="flex items-center gap-3">
        {/* Active company switcher pill */}
        <div className="relative flex items-center gap-2 rounded-lg border border-slate-200/90 bg-slate-50/80 px-3 py-1.5 transition-colors hover:border-slate-300 hover:bg-white">
          <Building2 className="h-3.5 w-3.5 shrink-0 text-brand-600" />
          <select
            aria-label="Active Company"
            className="appearance-none bg-transparent pr-5 text-xs font-semibold text-slate-800 focus:outline-none"
            value={activeCompany?.id ?? ''}
            onChange={(e) => {
              const found = companies.find((c) => c.id === e.target.value)
              if (found) setActiveCompany(found)
            }}
          >
            {companies.length === 0 && <option value="">No company</option>}
            {companies.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.tally_version === 'PRIME' ? 'Prime' : 'ERP 9'})
              </option>
            ))}
          </select>
          <ChevronDown className="pointer-events-none absolute right-2 h-3.5 w-3.5 text-slate-400" />
        </div>

        {/* Live engine status indicator */}
        <div
          className={clsx(
            'inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold ring-1 ring-inset',
            status === 'running'  && 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
            status === 'starting' && 'bg-amber-50 text-amber-700 ring-amber-600/20',
            status === 'error'    && 'bg-rose-50 text-rose-700 ring-rose-600/20'
          )}
        >
          <span className="relative flex h-2 w-2">
            {status === 'running' && (
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
            )}
            <span
              className={clsx(
                'relative inline-flex h-2 w-2 rounded-full',
                status === 'running'  && 'bg-emerald-500',
                status === 'starting' && 'bg-amber-500',
                status === 'error'    && 'bg-rose-500'
              )}
            />
          </span>
          <span className="hidden sm:inline">
            {status === 'running' ? 'Engine Online' : status === 'error' ? 'Engine Offline' : 'Connecting'}
          </span>
        </div>
      </div>
    </header>
  )
}
