import { Fragment, useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, X, Trash2, Download, Send, ChevronDown, ChevronRight, ShieldCheck, FileText, FileSpreadsheet, FileJson, FileCheck, Loader2, CheckCircle2, AlertTriangle, RotateCcw, Ban } from 'lucide-react'
import toast from 'react-hot-toast'
import { clsx } from 'clsx'
import { vouchersService, Voucher } from '../../services/vouchers'
import { filesService, UploadedFile } from '../../services/files'
import { useAppStore } from '../../store/appStore'
import { usePushStore } from '../../store/pushStore'
import { PageHeader, EmptyState } from '../../components/ui'

const formatElapsed = (seconds: number) =>
  seconds < 60 ? `${seconds}s` : `${Math.floor(seconds / 60)}m ${String(seconds % 60).padStart(2, '0')}s`

export default function Vouchers() {
  const { activeCompany } = useAppStore()
  const queryClient = useQueryClient()
  const [expanded, setExpanded] = useState<Set<string>>(new Set())
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [fileFilter, setFileFilter] = useState('ALL')
  const [busy, setBusy] = useState(false)
  const [revertBusy, setRevertBusy] = useState(false)
  const [exportOpen, setExportOpen] = useState(false)
  const [elapsed, setElapsed] = useState(0)

  // Push state lives in a global store so the status bar survives tab changes
  // and the run keeps going in the background.
  const push = usePushStore()

  useEffect(() => {
    if (push.phase !== 'running') return
    const startedAt = push.startedAt
    setElapsed(0)
    const id = window.setInterval(() => {
      setElapsed(Math.floor((Date.now() - startedAt) / 1000))
    }, 500)
    return () => window.clearInterval(id)
  }, [push.phase, push.startedAt])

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

  // Revert every voucher that this run actually imported.
  const revertableRunIds = push.runIds.filter(
    (id) => vouchers.find((v) => v.voucher_id === id)?.import_status === 'IMPORTED'
  )
  const handleRevertRun = async () => {
    if (!activeCompany || revertableRunIds.length === 0) return
    setRevertBusy(true)
    try {
      await push.revert({
        companyId: activeCompany.id,
        tallyVersion: activeCompany.tally_version,
        voucherIds: revertableRunIds,
      })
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

      {/* Push-to-Tally status bar (persists across tab changes) */}
      {push.phase !== 'idle' && (() => {
        const percent = push.total > 0 ? Math.min(100, Math.round((push.done / push.total) * 100)) : 0
        const remaining = Math.max(push.total - push.done, 0)
        const hasFailures = (push.phase === 'done' || push.phase === 'cancelled') && push.failed > 0
        return (
          <div
            role="status"
            aria-live="polite"
            className={clsx(
              'overflow-hidden rounded-2xl border bg-white shadow-card',
              push.phase === 'running' && 'border-brand-200',
              push.phase === 'done' && (hasFailures ? 'border-amber-200' : 'border-emerald-200'),
              push.phase === 'cancelled' && 'border-slate-300',
              push.phase === 'error' && 'border-rose-200'
            )}
          >
            <div className="flex items-start gap-3 p-4">
              <span
                className={clsx(
                  'mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full',
                  push.phase === 'running' && 'bg-brand-50 text-brand-600',
                  hasFailures && 'bg-amber-50 text-amber-600',
                  push.phase === 'done' && !hasFailures && 'bg-emerald-50 text-emerald-600',
                  push.phase === 'cancelled' && 'bg-slate-100 text-slate-500',
                  push.phase === 'error' && 'bg-rose-50 text-rose-600'
                )}
              >
                {push.phase === 'running' && <Loader2 className="h-4 w-4 animate-spin" />}
                {push.phase === 'done' && (hasFailures ? <AlertTriangle className="h-4 w-4" /> : <CheckCircle2 className="h-4 w-4" />)}
                {push.phase === 'cancelled' && <Ban className="h-4 w-4" />}
                {push.phase === 'error' && <AlertTriangle className="h-4 w-4" />}
              </span>

              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-slate-900">
                  {push.phase === 'running' &&
                    (push.dryRun
                      ? `Validating ${push.done} of ${push.total} voucher(s)…`
                      : `Pushing ${push.done} of ${push.total} voucher(s) to Tally…`)}
                  {push.phase === 'done' &&
                    (push.dryRun
                      ? `Validation complete — ${push.imported} of ${push.total} OK`
                      : `Import complete — ${push.imported} imported, ${push.failed} failed${push.skipped ? `, ${push.skipped} skipped` : ''}`)}
                  {push.phase === 'cancelled' && `Push cancelled — ${push.done} of ${push.total} processed`}
                  {push.phase === 'error' && 'Push to Tally failed'}
                </p>
                <p className="mt-0.5 text-xs text-slate-500">
                  {push.phase === 'running' &&
                    `${percent}% · ${remaining} remaining · Elapsed ${formatElapsed(elapsed)}`}
                  {push.phase === 'done' &&
                    (hasFailures
                      ? `${push.total - push.failed} of ${push.total} pushed · check the Tally column for failures.`
                      : push.skipped
                        ? `Nothing new was pushed — ${push.skipped} voucher(s) were already in Tally.`
                        : `All ${push.total} voucher(s) accepted by Tally.`)}
                  {push.phase === 'cancelled' &&
                    `${push.imported} imported so far · resume any time — already-imported vouchers are skipped.`}
                  {push.phase === 'error' && push.message}
                </p>
              </div>

              <div className="flex shrink-0 items-center gap-2">
                <span
                  className={clsx(
                    'tabular-nums text-sm font-bold',
                    push.phase === 'running' && 'text-brand-600',
                    hasFailures && 'text-amber-600',
                    push.phase === 'done' && !hasFailures && 'text-emerald-600',
                    push.phase === 'cancelled' && 'text-slate-500',
                    push.phase === 'error' && 'text-rose-600'
                  )}
                >
                  {percent}%
                </span>

                {push.phase === 'running' && (
                  <button
                    onClick={() => push.cancelPush()}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-800"
                    title="Cancel the push"
                  >
                    <Ban className="h-3.5 w-3.5" />
                    Cancel
                  </button>
                )}

                {(push.phase === 'done' || push.phase === 'cancelled') && revertableRunIds.length > 0 && (
                  <button
                    onClick={handleRevertRun}
                    disabled={revertBusy}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-600 transition-colors hover:bg-rose-50 hover:text-rose-600 disabled:opacity-50"
                    title="Delete these entries from Tally and reset them to pending"
                  >
                    {revertBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RotateCcw className="h-3.5 w-3.5" />}
                    Revert ({revertableRunIds.length})
                  </button>
                )}

                {push.phase !== 'running' && (
                  <button
                    onClick={() => push.dismiss()}
                    className="grid h-8 w-8 shrink-0 place-items-center rounded-lg text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700"
                    aria-label="Dismiss status"
                  >
                    <X className="h-4 w-4" />
                  </button>
                )}
              </div>
            </div>

            {/* Progress track */}
            <div
              className="h-1.5 w-full bg-slate-100"
              role="progressbar"
              aria-valuenow={percent}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label="Vouchers pushed"
            >
              <div
                className={clsx(
                  'h-full rounded-r-full transition-[width] duration-500 ease-out',
                  push.phase === 'running' && 'bg-gradient-to-r from-brand-400 to-brand-600',
                  hasFailures && 'bg-amber-500',
                  push.phase === 'done' && !hasFailures && 'bg-emerald-500',
                  push.phase === 'cancelled' && 'bg-slate-400',
                  push.phase === 'error' && 'bg-rose-500'
                )}
                style={{ width: `${percent}%` }}
              />
            </div>
          </div>
        )
      })()}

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
              {filtered.map((v: Voucher) => {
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
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
