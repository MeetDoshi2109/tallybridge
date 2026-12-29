import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { GitMerge, CheckCircle2, AlertTriangle, RefreshCw } from 'lucide-react'
import toast from 'react-hot-toast'
import { clsx } from 'clsx'
import { api } from '../../services/api'
import { useAppStore } from '../../store/appStore'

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
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Bank Reconciliation</h1>
          <p className="text-sm text-slate-500">Match approved bank transactions against vouchers imported into Tally.</p>
        </div>
        <button
          onClick={() => runMutation.mutate()}
          disabled={runMutation.isPending}
          className="btn-primary"
        >
          <RefreshCw className={clsx('h-4 w-4', runMutation.isPending && 'animate-spin')} />
          {runMutation.isPending ? 'Running…' : 'Run Reconciliation'}
        </button>
      </div>

      {/* Summary KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="card flex items-center gap-4 p-5">
          <div className="rounded-xl bg-blue-50 p-3">
            <GitMerge className="h-5 w-5 text-blue-600" />
          </div>
          <div>
            <p className="text-2xl font-bold text-slate-900">{rows.length}</p>
            <p className="text-xs font-medium text-slate-500">Checked Transactions</p>
          </div>
        </div>
        <div className="card flex items-center gap-4 p-5">
          <div className="rounded-xl bg-emerald-50 p-3">
            <CheckCircle2 className="h-5 w-5 text-emerald-600" />
          </div>
          <div>
            <p className="text-2xl font-bold text-emerald-700">{matched}</p>
            <p className="text-xs font-medium text-slate-500">Matched with Tally</p>
          </div>
        </div>
        <div className="card flex items-center gap-4 p-5">
          <div className="rounded-xl bg-amber-50 p-3">
            <AlertTriangle className="h-5 w-5 text-amber-600" />
          </div>
          <div>
            <p className="text-2xl font-bold text-amber-700">{unmatched}</p>
            <p className="text-xs font-medium text-slate-500">Unmatched</p>
          </div>
        </div>
      </div>

      {/* Results Table */}
      <div className="card overflow-hidden p-0">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr>
                {['Date', 'Narration', 'Amount', 'Matched Voucher', 'Status'].map((h) => (
                  <th key={h} className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wide text-slate-500">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {isLoading && (
                <tr><td colSpan={5} className="px-4 py-8 text-center text-slate-400">Loading…</td></tr>
              )}
              {!isLoading && rows.length === 0 && (
                <tr><td colSpan={5} className="px-4 py-8 text-center text-slate-400">No reconciliation results yet. Click "Run Reconciliation" after approving transactions and importing vouchers.</td></tr>
              )}
              {rows.map((r) => (
                <tr key={r.id} className="hover:bg-slate-50">
                  <td className="whitespace-nowrap px-4 py-3 text-slate-700">{r.transaction_date}</td>
                  <td className="max-w-xs truncate px-4 py-3 text-slate-800">{r.narration}</td>
                  <td className={clsx('whitespace-nowrap px-4 py-3 font-medium', r.direction === 'DR' ? 'text-red-600' : 'text-emerald-600')}>
                    ₹{r.amount} <span className="text-xs text-slate-400">{r.direction}</span>
                  </td>
                  <td className="px-4 py-3 text-slate-600">
                    {r.matched_voucher_id ? `${r.voucher_type} (${r.voucher_date})` : '—'}
                  </td>
                  <td className="px-4 py-3">
                    <span className={r.status === 'MATCHED' ? 'badge badge-green' : 'badge badge-yellow'}>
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
