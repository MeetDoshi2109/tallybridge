import { Fragment, useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, X, Trash2, Download, Send, ChevronDown, ChevronRight, ShieldCheck, FileText, FileSpreadsheet, FileJson, FileCheck, RotateCcw } from 'lucide-react'
import toast from 'react-hot-toast'
import { clsx } from 'clsx'
import { vouchersService, Voucher } from '../../services/vouchers'
import { filesService, UploadedFile } from '../../services/files'
import { useAppStore } from '../../store/appStore'
import { usePushStore } from '../../store/pushStore'
import { PageHeader, EmptyState } from '../../components/ui'

export default function Vouchers() {
  const { activeCompany } = useAppStore()
  const queryClient = useQueryClient()
  const [expanded, setExpanded] = useState<Set<string>>(new Set())
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [fileFilter, setFileFilter] = useState('ALL')
  const [busy, setBusy] = useState(false)
  const [revertBusy, setRevertBusy] = useState(false)
  const [exportOpen, setExportOpen] = useState(false)
  // Mount only this many rows at a time so a large voucher list doesn't build
  // thousands of DOM nodes up front; the rest load on scroll.
  const [listRenderCap, setListRenderCap] = useState(200)

  // The push run is driven by this global store (rendered by the layout-level
  // <PushStatusBar />), so it keeps going while the user switches tabs.
  const push = usePushStore()

  const { data: vouchers = [], isLoading } = useQuery({
    queryKey: ['vouchers', activeCompany?.id],
    queryFn: () => vouchersService.list(activeCompany ? { company_id: activeCompany.id } : undefined),
  })

  const { data: files = [] } = useQuery<UploadedFile[]>({
    queryKey: ['files', activeCompany?.id],
    queryFn: () => filesService.list(activeCompany?.id),
    enabled: !!activeCompany,
  })

  const filtered = vouchers.filter((v) => {
    if (statusFilter !== 'ALL' && v.approval_status !== statusFilter) return false
    if (fileFilter !== 'ALL' && v.file_id !== fileFilter) return false
    return true
  })

  // Windowed rendering — same idea as the Transactions list.
  const visibleVouchers = listRenderCap >= filtered.length ? filtered : filtered.slice(0, listRenderCap)
  const hasMoreVouchers = listRenderCap < filtered.length

  useEffect(() => {
    setListRenderCap(200)
  }, [statusFilter, fileFilter, activeCompany?.id])

  const loadMoreRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!hasMoreVouchers) return
    const el = loadMoreRef.current
    if (!el) return
    const io = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting) {
          setListRenderCap((c) => (c >= filtered.length ? c : c + 200))
        }
      },
      { rootMargin: '400px' }
    )
    io.observe(el)
    return () => io.disconnect()
  }, [hasMoreVouchers, filtered.length])

  const approvedIds = vouchers.filter((v) => v.approval_status === 'APPROVED').map((v) => v.voucher_id)
  const pendingIds = vouchers.filter((v) => v.approval_status === 'PENDING').map((v) => v.voucher_id)
  // Only push approved vouchers that have NOT already been imported. This is the
  // client-side half of the "no double entries" guarantee — a resumed push
  // skips everything Tally has already accepted.
  const pushableIds = vouchers
    .filter((v) => v.approval_status === 'APPROVED' && v.import_status !== 'IMPORTED')
    .map((v) => v.voucher_id)
  const importedCount = vouchers.filter((v) => v.import_status === 'IMPORTED').length

  const pushRunning = push.phase === 'running'
  const disabled = busy || pushRunning

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ['vouchers'] })
    queryClient.invalidateQueries({ queryKey: ['files'] })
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
    if (pushableIds.length === 0) {
      toast.error(
        importedCount > 0
          ? 'Every approved voucher has already been imported to Tally — nothing to push.'
          : 'Approve at least one voucher before importing.'
      )
      return
    }
    // The store drives the sequential push so it keeps running across tab changes.
    await push.startPush({
      companyId: activeCompany.id,
      tallyVersion: activeCompany.tally_version,
      voucherIds: pushableIds,
      dryRun,
    })
  }

  // Revert (delete from Tally) a single voucher.
  const handleRevert = async (id: string) => {
    if (!activeCompany) return
    setRevertBusy(true)
    try {
      await push.revert({ companyId: activeCompany.id, tallyVersion: activeCompany.tally_version, voucherIds: [id] })
    } finally {
      setRevertBusy(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Workspace"
        title="Vouchers"
        description="Verify balanced double-entry vouchers, export XML, or push to Tally."
        icon={FileCheck}
        actions={
          <>
            {pendingIds.length > 0 && (
              <button onClick={handleBulkApprove} disabled={disabled} className="btn-secondary">
                <Check className="h-4 w-4 text-emerald-600" />
                Approve All ({pendingIds.length})
              </button>
            )}
            <button onClick={handleDownloadXml} disabled={disabled || approvedIds.length === 0} className="btn-secondary">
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
                  <div className="absolute right-0 z-20 mt-1 w-40 overflow-hidden rounded-xl border border-slate-200 bg-white py-1 shadow-pop">
                    {([
                      { fmt: 'csv', label: 'CSV', Icon: FileText },
                      { fmt: 'excel', label: 'Excel', Icon: FileSpreadsheet },
                      { fmt: 'pdf', label: 'PDF', Icon: FileText },
                      { fmt: 'json', label: 'JSON', Icon: FileJson },
                    ] as const).map(({ fmt, label, Icon }) => (
                      <button
                        key={fmt}
                        onClick={() => handleExport(fmt)}
                        className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-slate-700 transition-colors hover:bg-slate-50"
                      >
                        <Icon className="h-4 w-4 text-slate-400" />
                        {label}
                      </button>
                    ))}
                  </div>
                </>
              )}
            </div>
            <button onClick={() => handleImportToTally(true)} disabled={disabled || pushableIds.length === 0} className="btn-secondary">
              <ShieldCheck className="h-4 w-4" />
              Dry Run
            </button>
            <button onClick={() => handleImportToTally(false)} disabled={disabled || pushableIds.length === 0} className="btn-primary">
              <Send className="h-4 w-4" />
              Push to Tally ({pushableIds.length})
            </button>
          </>
        }
      />

      {/* Push progress is shown by the global <PushStatusBar /> in MainLayout,
          so it stays visible (and keeps running) across every tab. */}

      {/* Filter pills + uploaded-file dropdown */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-xl border border-slate-200 bg-white p-1 shadow-xs">
          {['ALL', 'PENDING', 'APPROVED', 'REJECTED'].map((s) => (
            <button
              key={s}
              onClick={() => setStatusFilter(s)}
              className={clsx(
                'rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors',
                statusFilter === s ? 'bg-brand-600 text-white shadow-xs' : 'text-slate-600 hover:bg-slate-100'
              )}
            >
              {s}
            </button>
          ))}
        </div>

        {files.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="voucher-file-filter" className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600">
              <FileText className="h-3.5 w-3.5 text-slate-400" />
              Uploaded file
            </label>
            <select
              id="voucher-file-filter"
              value={fileFilter}
              onChange={(e) => setFileFilter(e.target.value)}
              className="input max-w-md"
            >
              <option value="ALL">All uploaded files ({files.length})</option>
              {files.map((f) => (
                <option key={f.file_id} value={f.file_id}>
                  {f.filename} — {f.transaction_count} transaction{f.transaction_count === 1 ? '' : 's'}
                </option>
              ))}
            </select>
            {fileFilter !== 'ALL' && (
              <button
                onClick={() => setFileFilter('ALL')}
                className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-semibold text-slate-500 transition-colors hover:text-brand-600"
              >
                <X className="h-3.5 w-3.5" /> Clear
              </button>
            )}
          </div>
        )}
      </div>

      {/* Table */}
      <div className="card-flush">
        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th className="w-8 px-3" aria-label="Expand" />
                {['Date', 'Type', 'Narration', 'Amount', 'Balance', 'Approval', 'Tally', 'Actions'].map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {isLoading && (
                <tr><td colSpan={9} className="px-4 py-8 text-center text-slate-400">Loading…</td></tr>
              )}
              {!isLoading && filtered.length === 0 && (
                <tr>
                  <td colSpan={9}>
                    <EmptyState icon={FileCheck} title="No vouchers yet" description="Generate them from the Transactions page." />
                  </td>
                </tr>
              )}
              {visibleVouchers.map((v: Voucher) => {
                const isOpen = expanded.has(v.voucher_id)
                return (
                  <Fragment key={v.voucher_id}>
                    <tr>
                      <td className="px-3">
                        <button
                          onClick={() => toggleExpand(v.voucher_id)}
                          className="grid h-8 w-8 place-items-center rounded-lg text-slate-400 transition-colors hover:bg-slate-200/60 hover:text-slate-700"
                          title="Show ledger entries"
                          aria-label="Show ledger entries"
                        >
                          {isOpen ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                        </button>
                      </td>
                      <td className="whitespace-nowrap text-slate-700">{v.voucher_date}</td>
                      <td className="whitespace-nowrap">
                        <span className="badge badge-blue">{v.voucher_type}</span>
                      </td>
                      <td className="max-w-xs truncate text-slate-800" title={v.narration ?? ''}>
                        {v.narration ?? '—'}
                      </td>
                      <td className="whitespace-nowrap text-right font-semibold tabular-nums text-slate-900">
                        ₹{Number(v.total_amount).toLocaleString('en-IN', { minimumFractionDigits: 2 })}
                      </td>
                      <td>
                        <span className={v.is_balanced ? 'badge badge-green' : 'badge badge-red'}>
                          <span className="badge-dot" aria-hidden />
                          {v.is_balanced ? 'Balanced' : 'Unbalanced'}
                        </span>
                      </td>
                      <td>
                        <span
                          className={clsx('badge', {
                            'badge-yellow': v.approval_status === 'PENDING',
                            'badge-green': v.approval_status === 'APPROVED',
                            'badge-red': v.approval_status === 'REJECTED',
                          })}
                        >
                          <span className="badge-dot" aria-hidden />
                          {v.approval_status}
                        </span>
                      </td>
                      <td>
                        <span
                          className={clsx('badge', {
                            'badge-gray': v.import_status === 'PENDING',
                            'badge-green': v.import_status === 'IMPORTED',
                            'badge-red': v.import_status === 'FAILED',
                            'badge-yellow': v.import_status === 'PARTIAL',
                          })}
                        >
                          <span className="badge-dot" aria-hidden />
                          {v.import_status}
                        </span>
                      </td>
                      <td className="whitespace-nowrap">
                        <div className="flex items-center gap-1">
                          {v.import_status === 'IMPORTED' && (
                            <button
                              onClick={() => handleRevert(v.voucher_id)}
                              disabled={revertBusy}
                              className="grid h-8 w-8 place-items-center rounded-lg text-slate-500 transition-colors hover:bg-rose-50 hover:text-rose-600 disabled:opacity-50"
                              title="Revert — delete this entry from Tally"
                              aria-label="Revert voucher from Tally"
                            >
                              <RotateCcw className="h-4 w-4" />
                            </button>
                          )}
                          {v.approval_status !== 'APPROVED' && (
                            <button
                              onClick={() => handleApprove(v.voucher_id)}
                              className="grid h-8 w-8 place-items-center rounded-lg text-emerald-600 transition-colors hover:bg-emerald-50"
                              title="Approve"
                              aria-label="Approve voucher"
                            >
                              <Check className="h-4 w-4" />
                            </button>
                          )}
                          {v.approval_status !== 'REJECTED' && (
                            <button
                              onClick={() => handleReject(v.voucher_id)}
                              className="grid h-8 w-8 place-items-center rounded-lg text-amber-600 transition-colors hover:bg-amber-50"
                              title="Reject"
                              aria-label="Reject voucher"
                            >
                              <X className="h-4 w-4" />
                            </button>
                          )}
                          <button
                            onClick={() => handleDelete(v.voucher_id)}
                            className="grid h-8 w-8 place-items-center rounded-lg text-slate-400 transition-colors hover:bg-rose-50 hover:text-rose-600"
                            title="Delete"
                            aria-label="Delete voucher"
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
                                  <th className="px-3 py-2 text-left font-semibold">Ledger</th>
                                  <th className="px-3 py-2 text-right font-semibold">Debit (Dr)</th>
                                  <th className="px-3 py-2 text-right font-semibold">Credit (Cr)</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-slate-100">
                                {v.entries.map((e, i) => (
                                  <tr key={i}>
                                    <td className="px-3 py-2 font-medium text-slate-800">{e.ledger}</td>
                                    <td className="px-3 py-2 text-right tabular-nums text-rose-600">{e.debit !== '0.00' ? `₹${e.debit}` : '—'}</td>
                                    <td className="px-3 py-2 text-right tabular-nums text-emerald-600">{e.credit !== '0.00' ? `₹${e.credit}` : '—'}</td>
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
              {hasMoreVouchers && (
                <tr>
                  <td colSpan={9} className="px-4 py-4 text-center">
                    <div ref={loadMoreRef} />
                    <button
                      onClick={() => setListRenderCap((c) => c + 200)}
                      className="btn-secondary btn-sm"
                    >
                      Show more ({filtered.length - listRenderCap} remaining)
                    </button>
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
