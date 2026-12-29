import { useQuery } from '@tanstack/react-query'
import { api } from '../../services/api'

export default function History() {
  const { data, isLoading } = useQuery({
    queryKey: ['import-logs'],
    queryFn: () => api.get('/tally/imports').then((r) => r.data?.data ?? []),
  })

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold text-gray-900">Import History</h1>

      <div className="card overflow-hidden p-0">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b border-gray-200 bg-gray-50">
              <tr>
                {['Batch ID', 'Date', 'Submitted', 'Imported', 'Failed', 'Status'].map((h) => (
                  <th key={h} className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {isLoading && <tr><td colSpan={6} className="px-4 py-8 text-center text-gray-400">Loading…</td></tr>}
              {!isLoading && (!data || data.length === 0) && (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-gray-400">No import history yet.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
