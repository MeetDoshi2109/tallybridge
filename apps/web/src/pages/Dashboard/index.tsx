import { Link } from 'react-router-dom'
import {
  FileText,
  TrendingUp,
  AlertCircle,
  CheckCircle,
  ArrowUpRight,
  ArrowDownLeft,
  Upload,
  FileCheck,
  BookOpen,
  Scale,
  ArrowRight,
} from 'lucide-react'
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  PieChart,
  Pie,
  Cell,
} from 'recharts'
import { useEngineStatus } from '../../hooks/useEngineStatus'
import { useAppStore } from '../../store/appStore'

const STATUS_COLORS = ['#f59e0b', '#10b981', '#f43f5e']

export default function Dashboard() {
  const { activeCompany } = useAppStore()
  const { stats, status } = useEngineStatus(activeCompany?.id)

  const totalDebit = (stats?.total_debit_paise ?? 0) / 100
  const totalCredit = (stats?.total_credit_paise ?? 0) / 100
  const netFlow = totalCredit - totalDebit

  const kpis = [
    {
      label: 'Uploaded Files',
      value: stats?.total_files ?? 0,
      sub: 'Statements processed',
      icon: FileText,
      iconClass: 'bg-blue-50 text-blue-600 ring-blue-600/15',
    },
    {
      label: 'Extracted Transactions',
      value: stats?.total_transactions ?? 0,
      sub: `${stats?.total_ledgers ?? 0} Tally ledgers active`,
      icon: TrendingUp,
      iconClass: 'bg-violet-50 text-violet-600 ring-violet-600/15',
    },
    {
      label: 'Pending Vouchers',
      value: stats?.pending_vouchers ?? 0,
      sub: `${stats?.pending_transactions ?? 0} txns awaiting review`,
      icon: AlertCircle,
      iconClass: 'bg-amber-50 text-amber-600 ring-amber-600/15',
    },
    {
      label: 'Imported to Tally',
      value: stats?.imported_vouchers ?? 0,
      sub: `${stats?.approved_vouchers ?? 0} approved ready`,
      icon: CheckCircle,
      iconClass: 'bg-emerald-50 text-emerald-600 ring-emerald-600/15',
    },
  ]

  const cashFlowData = [
    { name: 'Debits (Outflow)', amount: Number(totalDebit.toFixed(2)), fill: '#ef4444' },
    { name: 'Credits (Inflow)', amount: Number(totalCredit.toFixed(2)), fill: '#10b981' },
  ]

  const statusData = [
    { name: 'Pending', value: stats?.pending_transactions ?? 0 },
    { name: 'Approved', value: stats?.approved_transactions ?? 0 },
    { name: 'Rejected', value: stats?.rejected_transactions ?? 0 },
  ].filter((d) => d.value > 0)

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Executive Overview</h1>
          <p className="mt-1 text-sm text-slate-500">
            {activeCompany
              ? `${activeCompany.name} · ${activeCompany.tally_version === 'PRIME' ? 'TallyPrime XML' : 'Tally.ERP 9 XML'}`
              : 'Select or create a company in Settings to get started'}
          </p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <Link to="/import" className="btn-primary">
            <Upload className="h-4 w-4" />
            Import Statement
          </Link>
          <Link to="/transactions" className="btn-secondary">
            Review Transactions
          </Link>
        </div>
      </div>

      {status === 'error' && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-medium text-rose-700">
          API Engine is offline. Run <code className="rounded bg-rose-100 px-1.5 py-0.5 text-xs">.\start_web.ps1</code> to reconnect.
        </div>
      )}

      {/* Financial summary strip */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="card relative overflow-hidden p-5">
          <div className="flex items-start justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Total Outflow (DR)</p>
              <p className="mt-2 text-2xl font-bold tabular-nums tracking-tight text-slate-900">
                ₹{totalDebit.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
              </p>
            </div>
            <div className="rounded-xl bg-rose-50 p-2.5 text-rose-600 ring-1 ring-inset ring-rose-600/15">
              <ArrowUpRight className="h-5 w-5" />
            </div>
          </div>
          <div className="mt-3 h-1 w-full overflow-hidden rounded-full bg-slate-100">
            <div
              className="h-full rounded-full bg-rose-500"
              style={{ width: totalDebit + totalCredit > 0 ? `${(totalDebit / (totalDebit + totalCredit)) * 100}%` : '0%' }}
            />
          </div>
        </div>

        <div className="card relative overflow-hidden p-5">
          <div className="flex items-start justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Total Inflow (CR)</p>
              <p className="mt-2 text-2xl font-bold tabular-nums tracking-tight text-slate-900">
                ₹{totalCredit.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
              </p>
            </div>
            <div className="rounded-xl bg-emerald-50 p-2.5 text-emerald-600 ring-1 ring-inset ring-emerald-600/15">
              <ArrowDownLeft className="h-5 w-5" />
            </div>
          </div>
          <div className="mt-3 h-1 w-full overflow-hidden rounded-full bg-slate-100">
            <div
              className="h-full rounded-full bg-emerald-500"
              style={{ width: totalDebit + totalCredit > 0 ? `${(totalCredit / (totalDebit + totalCredit)) * 100}%` : '0%' }}
            />
          </div>
        </div>

        <div className="card relative overflow-hidden bg-gradient-to-br from-slate-900 to-slate-800 p-5 text-white ring-1 ring-inset ring-white/10">
          <div className="flex items-start justify-between">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Net Cash Movement</p>
              <p className={`mt-2 text-2xl font-bold tabular-nums tracking-tight ${netFlow >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                {netFlow >= 0 ? '+' : '−'}₹{Math.abs(netFlow).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
              </p>
            </div>
            <div className="rounded-xl bg-white/10 p-2.5 text-slate-200">
              <Scale className="h-5 w-5" />
            </div>
          </div>
          <p className="mt-3 text-xs text-slate-400">Calculated from extracted bank statement lines</p>
        </div>
      </div>

      {/* Operational KPIs */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {kpis.map((stat) => (
          <div key={stat.label} className="card p-5 transition-shadow hover:shadow-md">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-500">{stat.label}</span>
              <div className={`rounded-lg p-2 ring-1 ring-inset ${stat.iconClass}`}>
                <stat.icon className="h-4 w-4" />
              </div>
            </div>
            <p className="mt-3 text-3xl font-bold tabular-nums tracking-tight text-slate-900">{stat.value}</p>
            <p className="mt-1 text-xs text-slate-400">{stat.sub}</p>
          </div>
        ))}
      </div>

      {/* Analytics Charts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="card">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold tracking-tight text-slate-900">Inflow vs Outflow</h2>
              <p className="text-xs text-slate-400">Cumulative statement volume in INR</p>
            </div>
          </div>
          {totalDebit === 0 && totalCredit === 0 ? (
            <div className="flex h-60 items-center justify-center rounded-xl bg-slate-50 text-sm text-slate-400">
              Import a bank statement to visualize cash flow.
            </div>
          ) : (
            <div className="h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={cashFlowData} barSize={56}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                  <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fontSize: 12, fill: '#64748b' }} />
                  <YAxis
                    axisLine={false}
                    tickLine={false}
                    tick={{ fontSize: 11, fill: '#64748b' }}
                    tickFormatter={(v) => `₹${(v / 100000).toFixed(1)}L`}
                  />
                  <Tooltip
                    cursor={{ fill: '#f8fafc' }}
                    contentStyle={{ borderRadius: 12, border: '1px solid #e2e8f0', boxShadow: '0 4px 12px rgba(15,23,42,0.08)' }}
                    formatter={(val: number) => [`₹${val.toLocaleString('en-IN', { minimumFractionDigits: 2 })}`, 'Amount']}
                  />
                  <Bar dataKey="amount" radius={[8, 8, 0, 0]}>
                    {cashFlowData.map((entry, idx) => (
                      <Cell key={idx} fill={entry.fill} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="card">
          <div className="mb-4">
            <h2 className="text-base font-semibold tracking-tight text-slate-900">Review Pipeline</h2>
            <p className="text-xs text-slate-400">Approval status across extracted transactions</p>
          </div>
          {statusData.length === 0 ? (
            <div className="flex h-60 items-center justify-center rounded-xl bg-slate-50 text-sm text-slate-400">
              No transactions yet.
            </div>
          ) : (
            <div className="flex h-60 items-center justify-center gap-6">
              <ResponsiveContainer width="58%" height="100%">
                <PieChart>
                  <Pie
                    data={statusData}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={56}
                    outerRadius={86}
                    paddingAngle={4}
                    strokeWidth={0}
                  >
                    {statusData.map((_, i) => (
                      <Cell key={i} fill={STATUS_COLORS[i % STATUS_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{ borderRadius: 12, border: '1px solid #e2e8f0', boxShadow: '0 4px 12px rgba(15,23,42,0.08)' }}
                  />
                </PieChart>
              </ResponsiveContainer>
              <div className="space-y-3 text-sm">
                {statusData.map((d, i) => (
                  <div key={d.name} className="flex items-center gap-2.5">
                    <span className="h-3 w-3 rounded-full" style={{ backgroundColor: STATUS_COLORS[i % STATUS_COLORS.length] }} />
                    <div>
                      <p className="text-xs font-medium text-slate-500">{d.name}</p>
                      <p className="text-base font-bold tabular-nums leading-tight text-slate-900">{d.value}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* 3-Step Workflow Shortcuts */}
      <div className="card">
        <h2 className="mb-4 text-base font-semibold tracking-tight text-slate-900">Automated Accounting Workflow</h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          {[
            {
              step: '01',
              title: 'Import Statements',
              desc: 'PDF, multi-sheet Excel, or CSV from any Indian bank.',
              href: '/import',
              icon: Upload,
            },
            {
              step: '02',
              title: 'Map & Bulk Clear',
              desc: 'Auto-narrate, detect Contra, and clear parties in one click.',
              href: '/transactions',
              icon: BookOpen,
            },
            {
              step: '03',
              title: 'Export to Tally',
              desc: 'Download XML with auto-created Ledger masters or push live.',
              href: '/vouchers',
              icon: FileCheck,
            },
          ].map((item) => (
            <Link
              key={item.step}
              to={item.href}
              className="group flex flex-col justify-between rounded-xl border border-slate-200/90 bg-slate-50/40 p-4 transition-all hover:border-brand-300 hover:bg-brand-50/40 hover:shadow-sm"
            >
              <div>
                <div className="mb-3 flex items-center justify-between">
                  <span className="font-mono text-xs font-bold text-brand-600">{item.step}</span>
                  <item.icon className="h-4 w-4 text-slate-400 transition-colors group-hover:text-brand-600" />
                </div>
                <p className="text-sm font-semibold text-slate-900">{item.title}</p>
                <p className="mt-1 text-xs leading-relaxed text-slate-500">{item.desc}</p>
              </div>
              <div className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-brand-600">
                Open <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
              </div>
            </Link>
          ))}
        </div>
      </div>
    </div>
  )
}
