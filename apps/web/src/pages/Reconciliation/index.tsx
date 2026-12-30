import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { GitMerge, CheckCircle2, AlertTriangle, RefreshCw } from 'lucide-react'
import toast from 'react-hot-toast'
import { clsx } from 'clsx'
import { api } from '../../services/api'
import { useAppStore } from '../../store/appStore'
import { PageHeader, StatCard, EmptyState } from '../../components/ui'

interface ReconciliationRow {
  id: string
  transaction_id: string
  transaction_date: string
  narration: string
  amount: string
  direction: 'DR' | 'CR'
  matched_voucher_id: string | null
  voucher_type: string | null
  voucher_date: string | null
  status: 'MATCHED' | 'UNMATCHED' | 'PARTIAL'
  created_at: string
}

export default function Reconciliation() {
  const { activeCompany } = useAppStore()
  const queryClient = useQueryClient()

  const { data: rows = [], isLoading } = useQuery<ReconciliationRow[]>({
    queryKey: ['reconciliation', activeCompany?.id],
    queryFn: () =>
      api
        .get('/reconciliation', { params: activeCompany ? { company_id: activeCompany.id } : undefined })
        .then((r) => r.data?.data ?? []),
  })

  const runMutation = useMutation({
    mutationFn: () => api.post('/reconciliation/run', { company_id: activeCompany?.id }),
    onSuccess: (res) => {
      const summary = res.data?.data
      toast.success(`Reconciliation complete: ${summary?.matched ?? 0} matched, ${summary?.unmatched ?? 0} unmatched`)
      queryClient.invalidateQueries({ queryKey: ['reconciliation'] })
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Reconciliation failed'),
  })

  const matched = rows.filter((r) => r.status === 'MATCHED').length
  const unmatched = rows.filter((r) => r.status === 'UNMATCHED').length

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Operations"
        title="Bank Reconciliation"
        description="Match approved bank transactions against vouchers imported into Tally."
        icon={GitMerge}
        actions={
          <button onClick={() => runMutation.mutate()} disabled={runMutation.isPending} className="btn-primary">
            <RefreshCw className={clsx('h-4 w-4', runMutation.isPending && 'animate-spin')} />
            {runMutation.isPending ? 'Running…' : 'Run Reconciliation'}
          </button>
        }
      />

      {/* Summary KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard label="Checked Transactions" value={rows.length} icon={GitMerge} tone="sky" />
        <StatCard label="Matched with Tally" value={matched} icon={CheckCircle2} tone="emerald" />
        <StatCard label="Unmatched" value={unmatched} icon={AlertTriangle} tone="amber" />
      </div>

      {/* Results Table */}
      <div className="card-flush">
        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                {['Date', 'Narration', 'Amount', 'Matched Voucher', 'Status'].map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {isLoading &&
                Array.from({ length: 3 }).map((_, i) => (
                  <tr key={i}>
                    {Array.from({ length: 5 }).map((__, j) => (
                      <td key={j}>
                        <div className="skeleton h-4 w-full max-w-[120px]" />
                      </td>
                    ))}
                  </tr>
                ))}

              {!isLoading && rows.length === 0 && (
                <tr>
                  <td colSpan={5}>
                    <EmptyState
                      icon={GitMerge}
                      title="No reconciliation results yet"
                      description='Approve transactions and import vouchers, then click "Run Reconciliation".'
                    />
                  </td>
                </tr>
              )}

              {rows.map((r) => (
                <tr key={r.id}>
                  <td className="whitespace-nowrap text-slate-700">{r.transaction_date}</td>
                  <td className="max-w-xs truncate text-slate-800">{r.narration}</td>
                  <td
                    className={clsx(
                      'whitespace-nowrap font-medium tabular-nums',
                      r.direction === 'DR' ? 'text-rose-600' : 'text-emerald-600'
                    )}
                  >
                    ₹{r.amount} <span className="text-xs text-slate-400">{r.direction}</span>
                  </td>
                  <td className="text-slate-600">
                    {r.matched_voucher_id ? `${r.voucher_type} (${r.voucher_date})` : '—'}
                  </td>
                  <td>
                    <span className={r.status === 'MATCHED' ? 'badge badge-green' : 'badge badge-yellow'}>
                      <span className="badge-dot" aria-hidden />
                      {r.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
