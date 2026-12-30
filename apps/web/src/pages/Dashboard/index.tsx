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
  LayoutDashboard,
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
import { PageHeader, StatCard, SectionCard, EmptyState } from '../../components/ui'

const STATUS_COLORS = ['#f59e0b', '#10b981', '#f43f5e']

const TOOLTIP_STYLE = {
  borderRadius: 12,
  border: '1px solid #e2e8f0',
  boxShadow: '0 8px 24px -8px rgba(15,23,42,0.20)',
  fontSize: 12,
}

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
      hint: 'Statements processed',
      icon: FileText,
      tone: 'sky' as const,
    },
    {
      label: 'Extracted Transactions',
      value: stats?.total_transactions ?? 0,
      hint: `${stats?.total_ledgers ?? 0} Tally ledgers active`,
      icon: TrendingUp,
      tone: 'violet' as const,
    },
    {
      label: 'Pending Vouchers',
      value: stats?.pending_vouchers ?? 0,
      hint: `${stats?.pending_transactions ?? 0} txns awaiting review`,
      icon: AlertCircle,
      tone: 'amber' as const,
    },
    {
      label: 'Imported to Tally',
      value: stats?.imported_vouchers ?? 0,
      hint: `${stats?.approved_vouchers ?? 0} approved ready`,
      icon: CheckCircle,
      tone: 'emerald' as const,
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

  const statementTotal = totalDebit + totalCredit

  const workflow = [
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
  ]

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Executive Overview"
        title={activeCompany ? activeCompany.name : 'Dashboard'}
        description={
          activeCompany
            ? `${activeCompany.tally_version === 'PRIME' ? 'TallyPrime' : 'Tally.ERP 9'} · XML bridge active`
            : 'Select or create a company in Settings to get started'
        }
        icon={LayoutDashboard}
        actions={
          <>
            <Link to="/import" className="btn-primary">
              <Upload className="h-4 w-4" />
              Import Statement
            </Link>
            <Link to="/transactions" className="btn-secondary">
              Review Transactions
            </Link>
          </>
        }
      />

      {status === 'error' && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-medium text-rose-700"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            The API engine is offline. Run{' '}
            <code className="rounded bg-rose-100 px-1.5 py-0.5 text-xs">.\start_web.ps1</code> to
            reconnect.
          </span>
        </div>
      )}

      {/* Financial summary strip */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div className="card p-5">
          <div className="flex items-start justify-between">
            <div>
              <p className="eyebrow text-rose-600">Total Outflow (DR)</p>
              <p className="mt-2 text-2xl font-bold tabular-nums tracking-tight text-slate-900">
                ₹{totalDebit.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
              </p>
            </div>
            <div className="rounded-xl bg-rose-50 p-2.5 text-rose-600 ring-1 ring-inset ring-rose-600/15">
              <ArrowUpRight className="h-5 w-5" />
            </div>
          </div>
          <div className="mt-4 h-1 w-full overflow-hidden rounded-full bg-slate-100">
            <div
              className="h-full rounded-full bg-rose-500 transition-all duration-500"
              style={{ width: statementTotal > 0 ? `${(totalDebit / statementTotal) * 100}%` : '0%' }}
            />
          </div>
        </div>

        <div className="card p-5">
          <div className="flex items-start justify-between">
            <div>
              <p className="eyebrow text-emerald-600">Total Inflow (CR)</p>
              <p className="mt-2 text-2xl font-bold tabular-nums tracking-tight text-slate-900">
                ₹{totalCredit.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
              </p>
            </div>
            <div className="rounded-xl bg-emerald-50 p-2.5 text-emerald-600 ring-1 ring-inset ring-emerald-600/15">
              <ArrowDownLeft className="h-5 w-5" />
            </div>
          </div>
          <div className="mt-4 h-1 w-full overflow-hidden rounded-full bg-slate-100">
            <div
              className="h-full rounded-full bg-emerald-500 transition-all duration-500"
              style={{ width: statementTotal > 0 ? `${(totalCredit / statementTotal) * 100}%` : '0%' }}
            />
          </div>
        </div>

        <div className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-slate-900 to-slate-800 p-5 text-white shadow-card ring-1 ring-inset ring-white/10">
          <div className="flex items-start justify-between">
            <div>
              <p className="eyebrow text-slate-400">Net Cash Movement</p>
              <p
                className={`mt-2 text-2xl font-bold tabular-nums tracking-tight ${
                  netFlow >= 0 ? 'text-emerald-400' : 'text-rose-400'
                }`}
              >
                {netFlow >= 0 ? '+' : '−'}₹
                {Math.abs(netFlow).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
              </p>
            </div>
            <div className="rounded-xl bg-white/10 p-2.5 text-slate-200">
              <Scale className="h-5 w-5" />
            </div>
          </div>
          <p className="mt-4 text-xs text-slate-400">Calculated from extracted bank statement lines</p>
        </div>
      </div>

      {/* Operational KPIs */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {kpis.map((stat) => (
          <StatCard
            key={stat.label}
            label={stat.label}
            value={stat.value}
            hint={stat.hint}
            icon={stat.icon}
            tone={stat.tone}
          />
        ))}
      </div>

      {/* Analytics Charts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <SectionCard title="Inflow vs Outflow" description="Cumulative statement volume in INR">
          {statementTotal === 0 ? (
            <EmptyState
              icon={TrendingUp}
              title="No cash flow yet"
              description="Import a bank statement to visualize money in and out."
            />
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
                    contentStyle={TOOLTIP_STYLE}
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
        </SectionCard>

        <SectionCard title="Review Pipeline" description="Approval status across extracted transactions">
          {statusData.length === 0 ? (
            <EmptyState
              icon={CheckCircle}
              title="Nothing to review"
              description="Once you extract transactions they will appear here by status."
            />
          ) : (
            <div className="flex h-60 items-center justify-center gap-8">
              <ResponsiveContainer width="55%" height="100%">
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
                  <Tooltip contentStyle={TOOLTIP_STYLE} />
                </PieChart>
              </ResponsiveContainer>
              <div className="space-y-3.5">
                {statusData.map((d, i) => (
                  <div key={d.name} className="flex items-center gap-2.5">
                    <span
                      className="h-3 w-3 shrink-0 rounded-full"
                      style={{ backgroundColor: STATUS_COLORS[i % STATUS_COLORS.length] }}
                    />
                    <div>
                      <p className="text-xs font-medium text-slate-500">{d.name}</p>
                      <p className="text-base font-bold tabular-nums leading-tight text-slate-900">{d.value}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </SectionCard>
      </div>

      {/* 3-Step Workflow Shortcuts */}
      <SectionCard title="Automated Accounting Workflow" description="From raw statement to a balanced Tally voucher">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          {workflow.map((item) => (
            <Link
              key={item.step}
              to={item.href}
              className="group flex flex-col justify-between rounded-xl border border-slate-200/90 bg-slate-50/40 p-4 transition-all duration-200 hover:-translate-y-0.5 hover:border-brand-300 hover:bg-brand-50/40 hover:shadow-card-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40"
            >
              <div>
                <div className="mb-3 flex items-center justify-between">
                  <span className="font-mono text-xs font-bold text-brand-600">{item.step}</span>
                  <item.icon className="h-4 w-4 text-slate-400 transition-colors group-hover:text-brand-600" />
                </div>
                <p className="text-sm font-semibold text-slate-900">{item.title}</p>
                <p className="mt-1 text-xs leading-relaxed text-slate-500">{item.desc}</p>
              </div>
              <div className="mt-4 inline-flex items-center gap-1 text-xs font-semibold text-brand-600">
                Open
                <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
              </div>
            </Link>
          ))}
        </div>
      </SectionCard>
    </div>
  )
}
