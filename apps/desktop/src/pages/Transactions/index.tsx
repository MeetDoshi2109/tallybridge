import { useQuery } from '@tanstack/react-query'
import { transactionsService, Transaction } from '../../services/transactions'
import { clsx } from 'clsx'

function statusBadge(status: string) {
  return clsx('badge', {
    'badge-yellow': status === 'PENDING',
    'badge-green':  status === 'APPROVED',
    'badge-red':    status === 'REJECTED',
  })
}

export default function Transactions() {
  const { data, isLoading } = useQuery({
    queryKey: ['transactions'],
    queryFn: () => transactionsService.list().then((r) => r.data.data ?? []),
  })

  const transactions: Transaction[] = data ?? []

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold text-gray-900">Transactions</h1>

      <div className="card overflow-hidden p-0">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b border-gray-200 bg-gray-50">
              <tr>
                {['Date', 'Narration', 'Debit', 'Credit', 'Suggested Ledger', 'Confidence', 'Status'].map((h) => (
                  <th key={h} className="px-4 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {isLoading && (
                <tr><td colSpan={7} className="px-4 py-8 text-center text-gray-400">Loading…</td></tr>
              )}
              {!isLoading && transactions.length === 0 && (
                <tr><td colSpan={7} className="px-4 py-8 text-center text-gray-400">No transactions yet. Import a document to get started.</td></tr>
              )}
              {transactions.map((t) => (
                <tr key={t.transaction_id} className="hover:bg-gray-50">
                  <td className="px-4 py-3 text-gray-700">{t.transaction_date}</td>
                  <td className="px-4 py-3 max-w-xs truncate text-gray-700">{t.narration}</td>
                  <td className="px-4 py-3 text-red-600">{t.debit_amount !== '0.00' ? `₹${t.debit_amount}` : '—'}</td>
                  <td className="px-4 py-3 text-green-600">{t.credit_amount !== '0.00' ? `₹${t.credit_amount}` : '—'}</td>
                  <td className="px-4 py-3 text-gray-700">{t.suggested_ledger ?? '—'}</td>
                  <td className="px-4 py-3 text-gray-500">{t.confidence_score != null ? `${t.confidence_score}%` : '—'}</td>
                  <td className="px-4 py-3">
                    <span className={statusBadge(t.approval_status)}>{t.approval_status}</span>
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
