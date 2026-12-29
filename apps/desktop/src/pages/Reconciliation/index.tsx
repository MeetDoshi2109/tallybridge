import { useQuery, useMutation } from '@tanstack/react-query'
import { api } from '../../services/api'
import toast from 'react-hot-toast'

export default function Reconciliation() {
  const { data, isLoading, refetch } = useQuery({
    queryKey: ['reconciliation'],
    queryFn: () => api.get('/reconciliation').then((r) => r.data?.data ?? []),
  })

  const runMutation = useMutation({
    mutationFn: () => api.post('/reconciliation/run'),
    onSuccess: () => { toast.success('Reconciliation started'); refetch() },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Failed'),
  })

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold text-gray-900">Bank Reconciliation</h1>
        <button onClick={() => runMutation.mutate()} className="btn-primary">
          {runMutation.isPending ? 'Running…' : 'Run Reconciliation'}
        </button>
      </div>

      <div className="card">
        {isLoading && <p className="text-sm text-gray-400">Loading…</p>}
        {!isLoading && (!data || data.length === 0) && (
          <p className="text-sm text-gray-400">No reconciliation results. Run reconciliation after importing vouchers.</p>
        )}
        {data && data.length > 0 && (
          <pre className="text-xs text-gray-700">{JSON.stringify(data, null, 2)}</pre>
        )}
      </div>
    </div>
  )
}
