import { useQuery } from '@tanstack/react-query'
import { vouchersService, Voucher } from '../../services/vouchers'
import { clsx } from 'clsx'
import toast from 'react-hot-toast'

export default function Vouchers() {
  const { data, isLoading, refetch } = useQuery({
    queryKey: ['vouchers'],
    queryFn: () => vouchersService.list().then((r) => r.data.data ?? []),
  })

  const vouchers: Voucher[] = data ?? []

  const handleApprove = async (id: string) => {
    try {
      await vouchersService.approve(id)
      toast.success('Voucher approved')
      refetch()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Approval failed')
    }
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold text-gray-900">Vouchers</h1>

      <div className="card overflow-hidden p-0">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b border-gray-200 bg-gray-50">
              <tr>
                {['Date', 'Type', 'Narration', 'Entries', 'Approval', 'Import', 'Actions'].map((h) => (
                  <th key={h} className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {isLoading && <tr><td colSpan={7} className="px-4 py-8 text-center text-gray-400">Loading…</td></tr>}
              {!isLoading && vouchers.length === 0 && (
                <tr><td colSpan={7} className="px-4 py-8 text-center text-gray-400">No vouchers yet. Generate them from approved transactions.</td></tr>
              )}
              {vouchers.map((v) => (
                <tr key={v.voucher_id} className="hover:bg-gray-50">
                  <td className="px-4 py-3 text-gray-700">{v.voucher_date}</td>
                  <td className="px-4 py-3 text-gray-700">{v.voucher_type}</td>
                  <td className="px-4 py-3 max-w-xs truncate text-gray-700">{v.narration}</td>
                  <td className="px-4 py-3 text-gray-500">{v.entries.length} lines</td>
                  <td className="px-4 py-3">
                    <span className={clsx('badge', {
                      'badge-yellow': v.approval_status === 'PENDING',
                      'badge-green':  v.approval_status === 'APPROVED',
                      'badge-red':    v.approval_status === 'REJECTED',
                    })}>
                      {v.approval_status}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <span className={clsx('badge', {
                      'badge-gray':   v.import_status === 'PENDING',
                      'badge-green':  v.import_status === 'IMPORTED',
                      'badge-red':    v.import_status === 'FAILED',
                    })}>
                      {v.import_status}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    {v.approval_status === 'PENDING' && (
                      <button
                        onClick={() => handleApprove(v.voucher_id)}
                        className="text-xs text-brand-600 hover:underline"
                      >
                        Approve
                      </button>
                    )}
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
