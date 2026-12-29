import { useState } from 'react'
import { useQuery, useMutation } from '@tanstack/react-query'
import { api } from '../../services/api'
import toast from 'react-hot-toast'

export default function Settings() {
  const { data: tallyStatus } = useQuery({
    queryKey: ['tally-status'],
    queryFn: () => api.post('/tally/detect').then((r) => r.data),
    retry: false,
  })

  const connectMutation = useMutation({
    mutationFn: () => api.post('/tally/connect'),
    onSuccess: () => toast.success('Connected to Tally'),
    onError: () => toast.error('Could not connect. Make sure Tally is running.'),
  })

  const [tallyHost, setTallyHost] = useState('127.0.0.1')
  const [tallyPort, setTallyPort] = useState('9000')

  return (
    <div className="max-w-xl space-y-6">
      <h1 className="text-2xl font-semibold text-gray-900">Settings</h1>

      {/* Tally connection */}
      <div className="card space-y-4">
        <h2 className="text-base font-semibold text-gray-900">Tally Connection</h2>
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium text-gray-600 mb-1">Host</label>
            <input
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm"
              value={tallyHost}
              onChange={(e) => setTallyHost(e.target.value)}
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-600 mb-1">Port</label>
            <input
              className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm"
              value={tallyPort}
              onChange={(e) => setTallyPort(e.target.value)}
            />
          </div>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={() => connectMutation.mutate()}
            className="btn-primary"
            disabled={connectMutation.isPending}
          >
            {connectMutation.isPending ? 'Connecting…' : 'Test Connection'}
          </button>
          {tallyStatus && (
            <span className="text-sm text-green-600">
              {tallyStatus.product} {tallyStatus.version} detected
            </span>
          )}
        </div>
      </div>

      {/* Engine info */}
      <div className="card space-y-2">
        <h2 className="text-base font-semibold text-gray-900">Engine</h2>
        <p className="text-sm text-gray-500">Local FastAPI engine bound to 127.0.0.1:8765</p>
      </div>
    </div>
  )
}
