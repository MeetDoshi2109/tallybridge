import { create } from 'zustand'
import toast from 'react-hot-toast'
import { queryClient } from '../queryClient'
import { vouchersService, Voucher } from '../services/vouchers'

export type PushPhase = 'idle' | 'running' | 'done' | 'error' | 'cancelled'

interface PushState {
  phase: PushPhase
  total: number
  done: number
  imported: number
  failed: number
  skipped: number
  dryRun: boolean
  startedAt: number
  message: string
  errors: string[]
  /** Voucher ids targeted by the current / most recent run (used by Revert). */
  runIds: string[]
}

interface StartOptions {
  companyId: string
  tallyVersion: string
  voucherIds: string[]
  dryRun: boolean
}

interface RevertOptions {
  companyId: string
  tallyVersion: string
  voucherIds: string[]
}

interface PushStore extends PushState {
  startPush: (opts: StartOptions) => Promise<void>
  cancelPush: () => void
  revert: (opts: RevertOptions) => Promise<void>
  dismiss: () => void
}

// Module-scoped flag so a cancel survives even if the page unmounts mid-run.
// Note: the flag is intentionally NOT persisted — a browser refresh starts clean.
let cancelRequested = false

const initialState: PushState = {
  phase: 'idle',
  total: 0,
  done: 0,
  imported: 0,
  failed: 0,
  skipped: 0,
  dryRun: false,
  startedAt: 0,
  message: '',
  errors: [],
  runIds: [],
}

function setVoucherStatus(companyId: string, voucherId: string, status: Voucher['import_status']) {
  queryClient.setQueryData<Voucher[]>(['vouchers', companyId], (old) =>
    (old ?? []).map((v) => (v.voucher_id === voucherId ? { ...v, import_status: status } : v))
  )
}

function refreshAll() {
  queryClient.invalidateQueries({ queryKey: ['vouchers'] })
  queryClient.invalidateQueries({ queryKey: ['engine-status'] })
  queryClient.invalidateQueries({ queryKey: ['import-logs'] })
}

/**
 * Push-to-Tally controller.
 *
 * Lives outside React so the run keeps going (and its progress bar stays
 * visible) while the user switches tabs. Combined with the backend skipping
 * already-imported vouchers, this means a resumed push can never create a
 * duplicate entry in Tally.
 */
export const usePushStore = create<PushStore>((set, get) => ({
  ...initialState,

  async startPush({ companyId, tallyVersion, voucherIds, dryRun }) {
    cancelRequested = false
    const total = voucherIds.length
    const startedAt = Date.now()
    set({
      phase: 'running',
      total,
      done: 0,
      imported: 0,
      failed: 0,
      skipped: 0,
      dryRun,
      startedAt,
      message: '',
      errors: [],
      runIds: [...voucherIds],
    })

    let imported = 0
    let failed = 0
    let skipped = 0
    const errors: string[] = []

    for (let i = 0; i < voucherIds.length; i++) {
      if (cancelRequested) {
        set({ phase: 'cancelled', done: i, imported, failed, skipped, errors })
        toast(`Push cancelled — ${i} of ${total} processed. Anything already imported is kept.`)
        refreshAll()
        return
      }

      const voucherId = voucherIds[i]
      try {
        // One voucher per request so each row's status is exact, and so the
        // backend can skip anything it has already imported.
        const res = await vouchersService.importToTally(companyId, [voucherId], tallyVersion, dryRun)
        imported += res.imported_count
        failed   += res.failed_count
        skipped  += res.skipped_count ?? 0
        if (res.errors?.length) errors.push(...res.errors)

        // Leave already-imported rows untouched; only update rows this request acted on.
        if ((res.skipped_count ?? 0) === 0) {
          setVoucherStatus(companyId, voucherId, res.failed_count > 0 ? 'FAILED' : 'IMPORTED')
        }
      } catch (err) {
        const message = err instanceof Error ? err.message : 'Could not reach Tally. Use Download XML instead.'
        set({ phase: 'error', done: i, imported, failed, skipped, message, errors })
        toast.error(message)
        refreshAll()
        return
      }

      set({ phase: 'running', done: i + 1, imported, failed, skipped })
    }

    set({ phase: 'done', done: total, imported, failed, skipped, errors })
    if (!dryRun && (failed > 0 || errors.length > 0)) {
      const reason = errors.length > 0 ? errors[0] : 'Tally rejected one or more vouchers.'
      toast.error(`Import finished: ${imported} imported, ${failed} failed. ${reason}`, { duration: 8000 })
    } else if (skipped > 0 && imported === 0 && failed === 0) {
      toast.success(`Nothing new to push — ${skipped} voucher(s) were already imported.`)
    } else {
      const tail = skipped > 0 ? `, ${skipped} already imported` : ''
      toast.success(
        dryRun
          ? `Dry run OK: ${total} voucher(s) validated for Tally`
          : `Import complete: ${imported} imported, ${failed} failed${tail}`
      )
    }
    refreshAll()
  },

  cancelPush() {
    if (get().phase === 'running') cancelRequested = true
  },

  async revert({ companyId, tallyVersion, voucherIds }) {
    if (!voucherIds.length) return
    try {
      const res = await vouchersService.revertFromTally(companyId, voucherIds, tallyVersion)
      const idSet = new Set(voucherIds)
      queryClient.setQueryData<Voucher[]>(['vouchers', companyId], (old) =>
        (old ?? []).map((v) => (idSet.has(v.voucher_id) ? { ...v, import_status: 'PENDING' } : v))
      )
      if (res.failed_count > 0) {
        const reason = res.errors && res.errors.length > 0 ? ` ${res.errors[0]}` : ''
        toast.error(
          `Reverted ${res.reverted_count} of ${voucherIds.length}; some could not be removed from Tally.${reason} ` +
            'Check Tally before re-pushing. See the Error Logs page for details.',
          { duration: 10000 }
        )
      } else {
        toast.success(`Reverted ${res.reverted_count} voucher(s) from Tally.`)
      }
      // The status bar described the push we just undid — clear it.
      if (get().phase === 'done' || get().phase === 'cancelled') set({ ...initialState })
      refreshAll()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Revert failed')
    }
  },

  dismiss() {
    set({ ...initialState })
  },
}))
