import { useQuery } from '@tanstack/react-query'
import { clsx } from 'clsx'
import { Clock } from 'lucide-react'
import { api } from '../../services/api'
import { useAppStore } from '../../store/appStore'
import { PageHeader, EmptyState } from '../../components/ui'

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
    <div className="space-y-6">
      <PageHeader
        eyebrow="Operations"
        title="Import History"
        description="Audit log of voucher import batches sent to TallyPrime / Tally.ERP 9."
        icon={Clock}
      />

      <div className="card-flush">
        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                {['Batch ID', 'Date', 'Submitted', 'Imported', 'Failed', 'Status'].map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {isLoading &&
                Array.from({ length: 3 }).map((_, i) => (
                  <tr key={i}>
                    {Array.from({ length: 6 }).map((__, j) => (
                      <td key={j}>
                        <div className="skeleton h-4 w-full max-w-[120px]" />
                      </td>
                    ))}
                  </tr>
                ))}

              {!isLoading && batches.length === 0 && (
                <tr>
                  <td colSpan={6}>
                    <EmptyState
                      icon={Clock}
                      title="No import batches yet"
                      description="Push approved vouchers from the Vouchers page and their import results will appear here."
                    />
                  </td>
                </tr>
              )}

              {batches.map((b) => (
                <tr key={b.batch_id}>
                  <td className="font-mono text-xs text-slate-700">{b.batch_id.slice(0, 8)}…</td>
                  <td className="whitespace-nowrap">{b.created_at}</td>
                  <td className="tabular-nums text-slate-800">{b.submitted}</td>
                  <td className="tabular-nums font-medium text-emerald-600">{b.imported}</td>
                  <td className="tabular-nums font-medium text-rose-600">{b.failed}</td>
                  <td>
                    <span
                      className={clsx('badge', {
                        'badge-green': b.status === 'IMPORTED',
                        'badge-red': b.status === 'FAILED',
                        'badge-yellow': b.status === 'PARTIAL',
                      })}
                    >
                      <span className="badge-dot" aria-hidden />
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
