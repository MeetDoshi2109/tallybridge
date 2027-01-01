import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { X, RotateCcw, Loader2, CheckCircle2, AlertTriangle, Ban } from 'lucide-react'
import { clsx } from 'clsx'
import { useAppStore } from '../store/appStore'
import { usePushStore } from '../store/pushStore'
import { vouchersService, Voucher } from '../services/vouchers'

const formatElapsed = (seconds: number) =>
  seconds < 60 ? `${seconds}s` : `${Math.floor(seconds / 60)}m ${String(seconds % 60).padStart(2, '0')}s`

/**
 * Global push-to-Tally status bar.
 *
 * Rendered from MainLayout (not the Vouchers page) so it stays on screen while
 * the user switches tabs. The run itself is driven by usePushStore, which lives
 * outside React, so the push keeps going regardless of which page is mounted.
 */
export default function PushStatusBar() {
  const { activeCompany } = useAppStore()
  const push = usePushStore()
  const [elapsed, setElapsed] = useState(0)
  const [revertBusy, setRevertBusy] = useState(false)

  const finished = push.phase === 'done' || push.phase === 'cancelled'

  // Only needed to compute which of this run's vouchers can still be reverted.
  const { data: vouchers = [] } = useQuery<Voucher[]>({
    queryKey: ['vouchers', activeCompany?.id],
    queryFn: () => vouchersService.list(activeCompany ? { company_id: activeCompany.id } : undefined),
    enabled: finished,
  })

  useEffect(() => {
    if (push.phase !== 'running') return
    const startedAt = push.startedAt
    setElapsed(0)
    const id = window.setInterval(() => {
      setElapsed(Math.floor((Date.now() - startedAt) / 1000))
    }, 500)
    return () => window.clearInterval(id)
  }, [push.phase, push.startedAt])

  if (push.phase === 'idle') return null

  const percent = push.total > 0 ? Math.min(100, Math.round((push.done / push.total) * 100)) : 0
  const remaining = Math.max(push.total - push.done, 0)
  const hasFailures = (push.phase === 'done' || push.phase === 'cancelled') && push.failed > 0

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
    <div
      role="status"
      aria-live="polite"
      className={clsx(
        'mb-6 overflow-hidden rounded-2xl border bg-white shadow-card',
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
                  ? `Nothing new was pushed — ${push.skipped} voucher(s) skipped${push.dupSkipped ? `, ${push.dupSkipped} of them duplicates` : ''}.`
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

          {finished && revertableRunIds.length > 0 && (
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
}
