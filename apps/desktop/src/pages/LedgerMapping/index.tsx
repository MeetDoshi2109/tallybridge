import { useQuery } from '@tanstack/react-query'
import { api } from '../../services/api'

interface MappingRule {
  id: string
  narration_pattern: string
  ledger_name: string
  confidence: number
}

export default function LedgerMapping() {
  const { data, isLoading } = useQuery<MappingRule[]>({
    queryKey: ['mappings'],
    queryFn: () => api.get('/mappings').then((r) => r.data?.data ?? []),
  })

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold text-gray-900">Ledger Mapping Rules</h1>
        <button className="btn-primary">Add Rule</button>
      </div>

      <div className="card overflow-hidden p-0">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b border-gray-200 bg-gray-50">
              <tr>
                {['Narration Pattern', 'Mapped Ledger', 'Confidence'].map((h) => (
                  <th key={h} className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {isLoading && <tr><td colSpan={3} className="px-4 py-8 text-center text-gray-400">Loading…</td></tr>}
              {!isLoading && (!data || data.length === 0) && (
                <tr><td colSpan={3} className="px-4 py-8 text-center text-gray-400">No mapping rules yet. They are created automatically as you approve transactions.</td></tr>
              )}
              {data?.map((rule) => (
                <tr key={rule.id} className="hover:bg-gray-50">
                  <td className="px-4 py-3 font-mono text-xs text-gray-700">{rule.narration_pattern}</td>
                  <td className="px-4 py-3 text-gray-700">{rule.ledger_name}</td>
                  <td className="px-4 py-3 text-gray-500">{rule.confidence}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
