import { useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Building2, Menu, ChevronDown, GitCommit, Download } from 'lucide-react'
import { clsx } from 'clsx'
import { useEngineStatus } from '../hooks/useEngineStatus'
import { useUpdateCheck } from '../hooks/useUpdateCheck'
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
  const { status, build } = useEngineStatus(activeCompany?.id)
  const { data: updateCheck } = useUpdateCheck()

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
    <header className="sticky top-0 z-30 flex h-16 shrink-0 items-center justify-between border-b border-slate-200/70 bg-white/80 px-4 backdrop-blur-xl sm:px-6 lg:px-8 print:hidden">
      <div className="flex min-w-0 items-center gap-3">
        <button
          onClick={() => setSidebarOpen(true)}
          className="grid h-10 w-10 place-items-center rounded-xl text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-800 lg:hidden"
          aria-label="Open navigation menu"
        >
          <Menu className="h-5 w-5" />
        </button>

        <div className="hidden min-w-0 items-center gap-2 sm:flex">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">TallyBridge</span>
          <span className="text-slate-300" aria-hidden>/</span>
          <span className="truncate text-sm font-semibold tracking-tight text-slate-800">{pageTitle}</span>
        </div>
      </div>

      <div className="flex items-center gap-2.5 sm:gap-3">
        {/* Build / commit id — confirms which GitHub push is deployed. */}
        {build?.commit_short && (
          <Link
            to="/settings"
            title={
              build.commit
                ? `Installed commit ${build.commit}${build.commit_date ? ` · ${new Date(build.commit_date).toLocaleString()}` : ''} · ${build.source}`
                : `Installed build ${build.version}`
            }
            className="inline-flex h-10 items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50/80 px-2.5 text-[11px] font-semibold text-slate-600 transition-colors hover:border-slate-300 hover:bg-white hover:text-slate-900"
          >
            <GitCommit className="h-3.5 w-3.5 shrink-0 text-slate-400" />
            <span className="hidden md:inline">v{build.version}</span>
            <span className="font-mono">{build.commit_short}</span>
          </Link>
        )}

        {/* Update badge — shown only when GitHub has a newer push than this build. */}
        {updateCheck?.update_available && (
          <Link
            to="/settings"
            title={
              updateCheck.latest?.commit_message
                ? `New build available: ${updateCheck.latest.commit_message}`
                : 'A newer build is available'
            }
            className="inline-flex h-10 items-center gap-1.5 rounded-xl bg-brand-600 px-3 text-[11px] font-semibold text-white shadow-sm transition-colors hover:bg-brand-700"
          >
            <Download className="h-3.5 w-3.5 shrink-0" />
            <span className="hidden sm:inline">Update available</span>
          </Link>
        )}

        {/* Active company switcher pill */}
        <div className="relative flex h-10 items-center gap-2 rounded-xl border border-slate-200 bg-slate-50/80 pl-3 pr-8 transition-colors hover:border-slate-300 hover:bg-white focus-within:border-brand-500 focus-within:bg-white focus-within:ring-4 focus-within:ring-brand-500/10">
          <Building2 className="h-4 w-4 shrink-0 text-brand-600" />
          <select
            aria-label="Active company"
            className="max-w-[9rem] appearance-none truncate bg-transparent text-xs font-semibold text-slate-800 focus:outline-none sm:max-w-[14rem]"
            value={activeCompany?.id ?? ''}
            onChange={(e) => {
              const found = companies.find((c) => c.id === e.target.value)
              if (found) setActiveCompany(found)
            }}
          >
            {companies.length === 0 && <option value="">No company connected</option>}
            {companies.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.tally_version === 'PRIME' ? 'Prime' : 'ERP 9'})
              </option>
            ))}
          </select>
          <ChevronDown className="pointer-events-none absolute right-2.5 h-3.5 w-3.5 text-slate-400" />
        </div>

        {/* Live engine status indicator */}
        <div
          role="status"
          className={clsx(
            'inline-flex h-10 items-center gap-2 rounded-xl px-3 text-[11px] font-semibold ring-1 ring-inset',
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
