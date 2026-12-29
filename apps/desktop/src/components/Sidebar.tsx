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
} from 'lucide-react'
import { clsx } from 'clsx'

const navigation = [
  { name: 'Dashboard',       href: '/dashboard',      icon: LayoutDashboard },
  { name: 'Import',          href: '/import',         icon: Upload },
  { name: 'Transactions',    href: '/transactions',   icon: List },
  { name: 'Ledger Mapping',  href: '/ledger-mapping', icon: BookOpen },
  { name: 'Vouchers',        href: '/vouchers',       icon: FileCheck },
  { name: 'Reconciliation',  href: '/reconciliation', icon: GitMerge },
  { name: 'History',         href: '/history',        icon: Clock },
  { name: 'Settings',        href: '/settings',       icon: Settings },
]

export default function Sidebar() {
  return (
    <aside className="flex w-60 flex-col border-r border-gray-200 bg-white">
      {/* Logo */}
      <div className="flex h-16 items-center px-6 border-b border-gray-200">
        <span className="text-lg font-bold text-brand-700">TallyBridge</span>
      </div>

      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto px-3 py-4">
        <ul className="space-y-1">
          {navigation.map((item) => (
            <li key={item.name}>
              <NavLink
                to={item.href}
                className={({ isActive }) =>
                  clsx(
                    'flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
                    isActive
                      ? 'bg-brand-50 text-brand-700'
                      : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900'
                  )
                }
              >
                <item.icon className="h-4 w-4 shrink-0" />
                {item.name}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>

      {/* Footer */}
      <div className="border-t border-gray-200 px-4 py-3">
        <p className="text-xs text-gray-400">TallyBridge v1.0</p>
      </div>
    </aside>
  )
}
