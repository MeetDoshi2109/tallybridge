import { useQuery } from '@tanstack/react-query'
import { api } from '../../services/api'
import { FileText, CheckCircle, AlertCircle, TrendingUp } from 'lucide-react'

interface DashboardStats {
  total_files: number
  total_transactions: number
  pending_vouchers: number
  imported_vouchers: number
}

export default function Dashboard() {
  const { data } = useQuery<DashboardStats>({
    queryKey: ['dashboard-stats'],
    queryFn: () => api.get('/health').then((r) => r.data?.stats ?? {}),
  })

  const stats = [
    { label: 'Files Uploaded',       value: data?.total_files ?? 0,         icon: FileText,    color: 'text-blue-600',  bg: 'bg-blue-50'  },
    { label: 'Transactions',         value: data?.total_transactions ?? 0,   icon: TrendingUp,  color: 'text-purple-600', bg: 'bg-purple-50'},
    { label: 'Pending Vouchers',     value: data?.pending_vouchers ?? 0,     icon: AlertCircle, color: 'text-yellow-600', bg: 'bg-yellow-50'},
    { label: 'Imported to Tally',    value: data?.imported_vouchers ?? 0,    icon: CheckCircle, color: 'text-green-600',  bg: 'bg-green-50' },
  ]

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-gray-900">Dashboard</h1>

      {/* Stats */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {stats.map((stat) => (
          <div key={stat.label} className="card flex items-center gap-4">
            <div className={`rounded-lg p-3 ${stat.bg}`}>
              <stat.icon className={`h-5 w-5 ${stat.color}`} />
            </div>
            <div>
              <p className="text-2xl font-bold text-gray-900">{stat.value}</p>
              <p className="text-sm text-gray-500">{stat.label}</p>
            </div>
          </div>
        ))}
      </div>

      {/* Quick actions */}
      <div className="card">
        <h2 className="mb-4 text-base font-semibold text-gray-900">Quick Actions</h2>
        <div className="flex flex-wrap gap-3">
          <a href="/import" className="btn-primary">Import Bank Statement</a>
          <a href="/import" className="btn-secondary">Import Excel</a>
          <a href="/vouchers" className="btn-secondary">Review Vouchers</a>
        </div>
      </div>
    </div>
  )
}
