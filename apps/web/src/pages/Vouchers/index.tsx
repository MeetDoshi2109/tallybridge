import { Fragment, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, X, Trash2, Download, Send, ChevronDown, ChevronRight, ShieldCheck, FileText, FileSpreadsheet, FileJson } from 'lucide-react'
import toast from 'react-hot-toast'
import { clsx } from 'clsx'
import { vouchersService, Voucher } from '../../services/vouchers'
import { useAppStore } from '../../store/appStore'

export default function Vouchers() {
  const { activeCompany } = useAppStore()
  const queryClient = useQueryClient()
  const [expanded, setExpanded] = useState<Set<string>>(new Set())
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [busy, setBusy] = useState(false)
  const [exportOpen, setExportOpen] = useState(false)

  const { data: vouchers = [], isLoading } = useQuery({
    queryKey: ['vouchers', activeCompany?.id],
    queryFn: () => vouchersService.list(activeCompany ? { company_id: activeCompany.id } : undefined),
  })

  const filtered = vouchers.filter((v) =>
    statusFilter === 'ALL' ? true : v.approval_status === statusFilter
  )

  const approvedIds = vouchers.filter((v) => v.approval_status === 'APPROVED').map((v) => v.voucher_id)
  const pendingIds = vouchers.filter((v) => v.approval_status === 'PENDING').map((v) => v.voucher_id)

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['vouchers'] })
    queryClient.invalidateQueries({ queryKey: ['engine-status'] })
    queryClient.invalidateQueries({ queryKey: ['import-logs'] })
  }

  const toggleExpand = (id: string) => {
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const handleApprove = async (id: string) => {
    try {
      await vouchersService.approve(id)
      toast.success('Voucher approved')
      refresh()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Approval failed')
    }
  }

  const handleReject = async (id: string) => {
    try {
      await vouchersService.reject(id)
      toast.success('Voucher rejected')
      refresh()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Reject failed')
    }
  }

  const handleDelete = async (id: string) => {
    try {
      await vouchersService.remove(id)
      toast.success('Voucher deleted')
      refresh()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Delete failed')
    }
  }

  const handleBulkApprove = async () => {
    if (pendingIds.length === 0) return
    setBusy(true)
    try {
      await vouchersService.bulkApprove(pendingIds)
      toast.success(`Approved ${pendingIds.length} voucher(s)`)
      refresh()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Bulk approve failed')
    } finally {
      setBusy(false)
    }
  }

  const handleExport = async (format: 'csv' | 'excel' | 'pdf' | 'json') => {
    setExportOpen(false)
    try {
      await vouchersService.exportFile(format, activeCompany?.id)
      toast.success(`Vouchers exported to ${format === 'excel' ? 'Excel' : format.toUpperCase()}`)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Export failed')
    }
  }

  const handleDownloadXml = async () => {
    if (!activeCompany) return
    if (approvedIds.length === 0) {
      toast.error('Approve at least one voucher before exporting XML.')
      return
    }
    setBusy(true)
    try {
      await vouchersService.downloadXml(activeCompany.id, approvedIds, activeCompany.tally_version)
      toast.success(`Exported ${approvedIds.length} approved voucher(s) as Tally XML`)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'XML export failed')
    } finally {
      setBusy(false)
    }
  }

  const handleImportToTally = async (dryRun: boolean) => {
    if (!activeCompany) return
    if (approvedIds.length === 0) {
      toast.error('Approve at least one voucher before importing.')
      return
    }
    setBusy(true)
    try {
      const res = await vouchersService.importToTally(
        activeCompany.id,
        approvedIds,
        activeCompany.tally_version,
        dryRun
      )
      if (!dryRun && (res.failed_count > 0 || (res.errors && res.errors.length > 0))) {
        const reason = res.errors && res.errors.length > 0 ? res.errors[0] : 'Tally rejected one or more vouchers.'
        toast.error(
          `Import finished: ${res.imported_count} imported, ${res.failed_count} failed. ${reason}`,
          { duration: 8000 }
        )
      } else {
        toast.success(
          dryRun
            ? `Dry run OK: ${res.submitted_count} voucher(s) validated for Tally`
            : `Import complete: ${res.imported_count} imported, ${res.failed_count} failed`
        )
      }
      refresh()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Could not reach Tally. Use Download XML instead.')
      refresh()
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Vouchers</h1>
          <p className="text-sm text-slate-500">Verify balanced double-entry vouchers, export XML, or push to Tally.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {pendingIds.length > 0 && (
            <button onClick={handleBulkApprove} disabled={busy} className="btn-secondary">
              <Check className="h-4 w-4 text-emerald-600" />
              Approve All ({pendingIds.length})
            </button>
          )}
          <button onClick={handleDownloadXml} disabled={busy || approvedIds.length === 0} className="btn-secondary">
            <Download className="h-4 w-4" />
            Download XML ({approvedIds.length})
          </button>
          <div className="relative">
            <button
              onClick={() => setExportOpen((v) => !v)}
              disabled={vouchers.length === 0}
              className="btn-secondary"
            >
              <Download className="h-4 w-4" />
              Export
              <ChevronDown className={clsx('h-3.5 w-3.5 transition-transform', exportOpen && 'rotate-180')} />
            </button>
            {exportOpen && (
              <>
                <div className="fixed inset-0 z-10" onClick={() => setExportOpen(false)} />
                <div className="absolute right-0 z-20 mt-1 w-40 overflow-hidden rounded-lg border border-slate-200 bg-white py-1 shadow-lg">
                  {([
                    { fmt: 'csv', label: 'CSV', Icon: FileText },
                    { fmt: 'excel', label: 'Excel', Icon: FileSpreadsheet },
                    { fmt: 'pdf', label: 'PDF', Icon: FileText },
                    { fmt: 'json', label: 'JSON', Icon: FileJson },
                  ] as const).map(({ fmt, label, Icon }) => (
                    <button
                      key={fmt}
                      onClick={() => handleExport(fmt)}
                      className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-slate-700 hover:bg-slate-50"
                    >
                      <Icon className="h-4 w-4 text-slate-400" />
                      {label}
                    </button>
                  ))}
                </div>
              </>
            )}
          </div>
          <button onClick={() => handleImportToTally(true)} disabled={busy || approvedIds.length === 0} className="btn-secondary">
            <ShieldCheck className="h-4 w-4" />
            Dry Run
          </button>
          <button onClick={() => handleImportToTally(false)} disabled={busy || approvedIds.length === 0} className="btn-primary">
            <Send className="h-4 w-4" />
            Push to Tally
          </button>
        </div>
      </div>

      {/* Filter pills */}
      <div className="flex gap-1.5">
        {['ALL', 'PENDING', 'APPROVED', 'REJECTED'].map((s) => (
          <button
            key={s}
            onClick={() => setStatusFilter(s)}
            className={clsx(
              'rounded-lg px-3 py-1.5 text-xs font-medium transition-colors',
              statusFilter === s
                ? 'bg-brand-600 text-white'
                : 'border border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
            )}
          >
            {s}
          </button>
        ))}
      </div>

      {/* Table */}
      <div className="card overflow-hidden p-0">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr>
                <th className="w-8 px-3 py-3" />
                {['Date', 'Type', 'Narration', 'Amount', 'Balance', 'Approval', 'Tally', 'Actions'].map((h) => (
                  <th key={h} className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wide text-slate-500">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {isLoading && (
                <tr><td colSpan={9} className="px-4 py-8 text-center text-slate-400">Loading…</td></tr>
              )}
              {!isLoading && filtered.length === 0 && (
                <tr><td colSpan={9} className="px-4 py-8 text-center text-slate-400">No vouchers yet. Generate them from the Transactions page.</td></tr>
              )}
              {filtered.map((v: Voucher) => {
                const isOpen = expanded.has(v.voucher_id)
                return (
                  <Fragment key={v.voucher_id}>
                    <tr className="hover:bg-slate-50">
                      <td className="px-3 py-3">
                        <button
                          onClick={() => toggleExpand(v.voucher_id)}
                          className="rounded p-1 text-slate-400 hover:bg-slate-200/60 hover:text-slate-700"
                          title="Show ledger entries"
                        >
                          {isOpen ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                        </button>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-slate-700">{v.voucher_date}</td>
                      <td className="whitespace-nowrap px-4 py-3">
                        <span className="badge badge-blue">{v.voucher_type}</span>
                      </td>
                      <td className="max-w-xs truncate px-4 py-3 text-slate-800" title={v.narration ?? ''}>
                        {v.narration ?? '—'}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3 text-right font-semibold tabular-nums text-slate-900">
                        ₹{Number(v.total_amount).toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                      </td>
                      <td className="px-4 py-3">
                        <span className={v.is_balanced ? 'badge badge-green' : 'badge badge-red'}>
                          {v.is_balanced ? 'Balanced' : 'Unbalanced'}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={clsx('badge', {
                            'badge-yellow': v.approval_status === 'PENDING',
                            'badge-green': v.approval_status === 'APPROVED',
                            'badge-red': v.approval_status === 'REJECTED',
                          })}
                        >
                          {v.approval_status}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={clsx('badge', {
                            'badge-gray': v.import_status === 'PENDING',
                            'badge-green': v.import_status === 'IMPORTED',
                            'badge-red': v.import_status === 'FAILED',
                            'badge-yellow': v.import_status === 'PARTIAL',
                          })}
                        >
                          {v.import_status}
                        </span>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3">
                        <div className="flex items-center gap-1">
                          {v.approval_status !== 'APPROVED' && (
                            <button
                              onClick={() => handleApprove(v.voucher_id)}
                              className="rounded p-1 text-emerald-600 hover:bg-emerald-50"
                              title="Approve"
                            >
                              <Check className="h-4 w-4" />
                            </button>
                          )}
                          {v.approval_status !== 'REJECTED' && (
                            <button
                              onClick={() => handleReject(v.voucher_id)}
                              className="rounded p-1 text-amber-600 hover:bg-amber-50"
                              title="Reject"
                            >
                              <X className="h-4 w-4" />
                            </button>
                          )}
                          <button
                            onClick={() => handleDelete(v.voucher_id)}
                            className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                            title="Delete"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </div>
                      </td>
                    </tr>
                    {isOpen && (
                      <tr className="bg-slate-50/70">
                        <td colSpan={9} className="px-10 py-3">
                          <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
                            <table className="w-full text-xs">
                              <thead className="border-b border-slate-100 bg-slate-50 text-slate-500">
                                <tr>
                                  <th className="px-3 py-2 text-left font-medium">Ledger</th>
                                  <th className="px-3 py-2 text-right font-medium">Debit (Dr)</th>
                                  <th className="px-3 py-2 text-right font-medium">Credit (Cr)</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-slate-100">
                                {v.entries.map((e, i) => (
                                  <tr key={i}>
                                    <td className="px-3 py-2 font-medium text-slate-800">{e.ledger}</td>
                                    <td className="px-3 py-2 text-right text-red-600">{e.debit !== '0.00' ? `₹${e.debit}` : '—'}</td>
                                    <td className="px-3 py-2 text-right text-emerald-600">{e.credit !== '0.00' ? `₹${e.credit}` : '—'}</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
