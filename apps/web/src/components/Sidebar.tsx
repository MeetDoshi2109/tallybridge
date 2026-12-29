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
      <p className="px-3 pb-1.5 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
        {label}
      </p>
      {items.map((item) => (
        <NavLink
          key={item.name}
          to={item.href}
          onClick={() => setSidebarOpen(false)}
          className={({ isActive }) =>
            clsx(
              'group flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] font-medium transition-all',
              isActive
                ? 'bg-white/10 text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]'
                : 'text-slate-400 hover:bg-white/[0.05] hover:text-slate-100'
            )
          }
        >
          {({ isActive }) => (
            <>
              <item.icon
                className={clsx(
                  'h-4 w-4 shrink-0 transition-colors',
                  isActive ? 'text-brand-400' : 'text-slate-500 group-hover:text-slate-300'
                )}
              />
              <span className="truncate">{item.name}</span>
              {isActive && <span className="ml-auto h-1.5 w-1.5 rounded-full bg-brand-400" />}
            </>
          )}
        </NavLink>
      ))}
    </div>
  )

  const content = (
    <aside className="flex h-full w-64 flex-col border-r border-slate-800/80 bg-[#0b1120] text-slate-200">
      {/* Brand header */}
      <div className="flex h-16 shrink-0 items-center justify-between border-b border-white/[0.06] px-5">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-indigo-600 text-white shadow-[0_2px_10px_rgba(37,99,235,0.4)]">
            <ArrowLeftRight className="h-4 w-4" />
          </div>
          <div>
            <p className="text-[15px] font-bold leading-tight tracking-tight text-white">TallyBridge</p>
            <p className="text-[11px] font-medium leading-tight text-slate-400">Accounting Automation</p>
          </div>
        </div>
        <button
          onClick={() => setSidebarOpen(false)}
          className="rounded-lg p-1 text-slate-400 hover:bg-white/10 hover:text-white lg:hidden"
          aria-label="Close menu"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* Navigation */}
      <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-5">
        {renderGroup('Workspace', primaryNav)}
        {renderGroup('Operations', operationsNav)}
      </nav>

      {/* Footer trust badge */}
      <div className="border-t border-white/[0.06] p-4">
        <div className="flex items-center gap-2.5 rounded-xl bg-white/[0.04] px-3 py-2.5 ring-1 ring-inset ring-white/[0.06]">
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
      <div className="hidden lg:block">{content}</div>

      {sidebarOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/60 backdrop-blur-sm"
            onClick={() => setSidebarOpen(false)}
          />
          <div className="relative z-10 h-full">{content}</div>
        </div>
      )}
    </>
  )
}
