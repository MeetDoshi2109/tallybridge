import { NavLink } from 'react-router-dom'
import {
  LayoutDashboard,
  Upload,
  List,
  BookOpen,
  FileCheck,
  GitMerge,
  Clock,
  Settings,
  X,
  ArrowLeftRight,
  ShieldCheck,
  BookMarked,
  AlertTriangle,
} from 'lucide-react'
import { clsx } from 'clsx'
import { useAppStore } from '../store/appStore'

const primaryNav = [
  { name: 'Dashboard',      href: '/dashboard',      icon: LayoutDashboard },
  { name: 'Import',         href: '/import',         icon: Upload },
  { name: 'Transactions',   href: '/transactions',   icon: List },
  { name: 'Ledger Mapping', href: '/ledger-mapping', icon: BookOpen },
  { name: 'Vouchers',       href: '/vouchers',       icon: FileCheck },
]

const operationsNav = [
  { name: 'Reconciliation', href: '/reconciliation', icon: GitMerge },
  { name: 'Import History', href: '/history',        icon: Clock },
  { name: 'Error Logs',     href: '/logs',           icon: AlertTriangle },
  { name: 'Settings',       href: '/settings',       icon: Settings },
  { name: 'Setup Guide',    href: '/guide',          icon: BookMarked },
]

export default function Sidebar() {
  const { sidebarOpen, setSidebarOpen } = useAppStore()

  const renderGroup = (label: string, items: typeof primaryNav) => (
    <div className="space-y-1">
      <p className="px-3 pb-2 text-[10px] font-bold uppercase tracking-[0.18em] text-slate-500">
        {label}
      </p>
      {items.map((item) => (
        <NavLink
          key={item.name}
          to={item.href}
          onClick={() => setSidebarOpen(false)}
          className={({ isActive }) =>
            clsx(
              'group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-[13px] font-medium transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-400/50',
              isActive
                ? 'bg-gradient-to-r from-white/[0.12] to-white/[0.03] text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]'
                : 'text-slate-400 hover:bg-white/[0.06] hover:text-slate-100'
            )
          }
        >
          {({ isActive }) => (
            <>
              {isActive && (
                <span className="absolute left-0 top-1/2 h-6 w-[3px] -translate-y-1/2 rounded-r-full bg-gradient-to-b from-brand-300 to-brand-500 shadow-[0_0_12px_rgba(96,165,250,0.6)]" />
              )}
              <item.icon
                className={clsx(
                  'h-[18px] w-[18px] shrink-0 transition-colors',
                  isActive ? 'text-brand-300' : 'text-slate-500 group-hover:text-slate-300'
                )}
              />
              <span className="truncate">{item.name}</span>
            </>
          )}
        </NavLink>
      ))}
    </div>
  )

  const content = (
    <aside className="relative flex h-full w-64 flex-col overflow-hidden border-r border-white/[0.06] bg-gradient-to-b from-[#0c1426] via-[#0a1020] to-[#080d18] text-slate-200">
      {/* Top highlight sweep */}
      <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-white/20 to-transparent" />
      <div aria-hidden className="pointer-events-none absolute -top-24 left-1/2 h-48 w-48 -translate-x-1/2 rounded-full bg-brand-500/20 blur-[80px]" />

      {/* Brand header */}
      <div className="relative flex h-16 shrink-0 items-center justify-between border-b border-white/[0.06] px-5">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-400 to-indigo-600 text-white shadow-[0_4px_16px_rgba(37,99,235,0.45)] ring-1 ring-inset ring-white/20">
            <ArrowLeftRight className="h-4 w-4" />
          </div>
          <div>
            <p className="text-[15px] font-bold leading-tight tracking-tight text-white">TallyBridge</p>
            <p className="text-[11px] font-medium leading-tight text-slate-400">Accounting Automation</p>
          </div>
        </div>
        <button
          onClick={() => setSidebarOpen(false)}
          className="grid h-9 w-9 place-items-center rounded-lg text-slate-400 transition-colors hover:bg-white/10 hover:text-white lg:hidden"
          aria-label="Close navigation menu"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* Navigation */}
      <nav className="relative flex-1 space-y-6 overflow-y-auto px-3 py-5">
        {renderGroup('Workspace', primaryNav)}
        {renderGroup('Operations', operationsNav)}
      </nav>

      {/* Footer trust badge */}
      <div className="relative border-t border-white/[0.06] p-4">
        <div className="flex items-center gap-2.5 rounded-xl bg-white/[0.04] px-3 py-2.5 ring-1 ring-inset ring-white/[0.08] backdrop-blur">
          <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-400" />
          <div className="min-w-0">
            <p className="truncate text-xs font-semibold text-slate-200">TallyPrime &amp; ERP 9</p>
            <p className="truncate text-[10px] text-slate-400">Balanced Double-Entry XML</p>
          </div>
        </div>
      </div>
    </aside>
  )

  return (
    <>
      <div className="sticky top-0 hidden h-dvh shrink-0 lg:block print:hidden">{content}</div>

      {sidebarOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 animate-fade-in bg-slate-950/60 backdrop-blur-sm"
            onClick={() => setSidebarOpen(false)}
          />
          <div className="relative z-10 h-full animate-slide-in-left">{content}</div>
        </div>
      )}
    </>
  )
}
