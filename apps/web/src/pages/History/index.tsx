import { useQuery } from '@tanstack/react-query'
import { clsx } from 'clsx'
import { api } from '../../services/api'
import { useAppStore } from '../../store/appStore'

interface ImportBatch {
  batch_id: string
  created_at: string
  submitted: number
  imported: number
  failed: number
  status: 'IMPORTED' | 'FAILED' | 'PARTIAL'
  last_response: string
}

export default function History() {
  const { activeCompany } = useAppStore()

  const { data: batches = [], isLoading } = useQuery<ImportBatch[]>({
    queryKey: ['import-logs', activeCompany?.id],
    queryFn: () =>
      api
        .get('/tally/imports', { params: activeCompany ? { company_id: activeCompany.id } : undefined })
        .then((r) => r.data?.data ?? []),
  })

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Import History</h1>
        <p className="text-sm text-slate-500">Audit log of voucher import batches sent to TallyPrime / Tally.ERP 9.</p>
      </div>

      <div className="card overflow-hidden p-0">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr>
                {['Batch ID', 'Date', 'Submitted', 'Imported', 'Failed', 'Status'].map((h) => (
                  <th key={h} className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wide text-slate-500">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {isLoading && (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-400">Loading…</td></tr>
              )}
              {!isLoading && batches.length === 0 && (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-400">No import batches recorded yet. Push approved vouchers from the Vouchers page to see logs here.</td></tr>
              )}
              {batches.map((b) => (
                <tr key={b.batch_id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-mono text-xs text-slate-700">{b.batch_id.slice(0, 8)}…</td>
                  <td className="whitespace-nowrap px-4 py-3 text-slate-600">{b.created_at}</td>
                  <td className="px-4 py-3 text-slate-800">{b.submitted}</td>
                  <td className="px-4 py-3 font-medium text-emerald-600">{b.imported}</td>
                  <td className="px-4 py-3 font-medium text-red-600">{b.failed}</td>
                  <td className="px-4 py-3">
                    <span
                      className={clsx('badge', {
                        'badge-green': b.status === 'IMPORTED',
                        'badge-red': b.status === 'FAILED',
                        'badge-yellow': b.status === 'PARTIAL',
                      })}
                    >
                      {b.status}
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
