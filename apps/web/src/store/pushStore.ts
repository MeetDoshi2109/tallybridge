import { create } from 'zustand'
import toast from 'react-hot-toast'
import { queryClient } from '../queryClient'
import { vouchersService, Voucher } from '../services/vouchers'

export type PushPhase = 'idle' | 'running' | 'done' | 'error' | 'cancelled'

/** How the user answered the "this entry already exists" pop-up. */
export type DuplicateChoice = 'make' | 'skip' | 'makeAll' | 'skipAll' | 'cancelAll'

export interface PendingDuplicate {
  voucherId: string
  /** Human-readable description of the matching Tally entry (date · amount · party). */
  detail: string
  /** How many of this run's vouchers are duplicates in total. */
  totalDuplicates: number
}

interface PushState {
  phase: PushPhase
  total: number
  done: number
  imported: number
  failed: number
  skipped: number
  /** Duplicates the user chose to skip (a subset of `skipped`). */
  dupSkipped: number
  dryRun: boolean
  startedAt: number
  message: string
  errors: string[]
  /** Voucher ids targeted by the current / most recent run (used by Revert). */
  runIds: string[]
  /** Set while the push is paused waiting for the user to answer a duplicate prompt. */
  pendingDuplicate: PendingDuplicate | null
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
  resolveDuplicate: (choice: DuplicateChoice) => void
  revert: (opts: RevertOptions) => Promise<void>
  dismiss: () => void
}

// Module-scoped flag so a cancel survives even if the page unmounts mid-run.
// Note: the flag is intentionally NOT persisted — a browser refresh starts clean.
let cancelRequested = false

// Resolver for the promise the push loop is awaiting while a duplicate prompt is
// open. Kept outside React, like the run itself.
let duplicateResolver: ((choice: DuplicateChoice) => void) | null = null

// How many vouchers to send per push request. The backend still pushes each one
// to Tally individually (so per-row status stays exact) — batching only removes
// the repeated browser→engine round-trip and its per-request Tally pre-flight.
const PUSH_BATCH_SIZE = 25

const initialState: PushState = {
  phase: 'idle',
  total: 0,
  done: 0,
  imported: 0,
  failed: 0,
  skipped: 0,
  dupSkipped: 0,
  dryRun: false,
  startedAt: 0,
  message: '',
  errors: [],
  runIds: [],
  pendingDuplicate: null,
}

function setVoucherStatuses(companyId: string, updates: { voucherId: string; status: Voucher['import_status'] }[]) {
  if (updates.length === 0) return
  const byId = new Map(updates.map((u) => [u.voucherId, u.status]))
  queryClient.setQueryData<Voucher[]>(['vouchers', companyId], (old) =>
    (old ?? []).map((v) => (byId.has(v.voucher_id) ? { ...v, import_status: byId.get(v.voucher_id)! } : v))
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
 *
 * Before pushing, the backend is asked which vouchers already exist in Tally
 * (same date, same party, same amount). When one is about to be pushed the run
 * pauses and waits for the user to choose: make the duplicate, skip it, skip
 * all remaining duplicates, make all of them, or cancel the whole run.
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
      dupSkipped: 0,
      dryRun,
      startedAt,
      message: '',
      errors: [],
      runIds: [...voucherIds],
      pendingDuplicate: null,
    })

    // Pre-flight: which of these already exist in Tally? Best-effort — if the
    // check can't run (Tally down, export unsupported) we just push as before.
    let duplicateIds = new Set<string>()
    let duplicateDetails: Record<string, string> = {}
    if (!dryRun && voucherIds.length > 0) {
      try {
        const check = await vouchersService.checkDuplicates(companyId, voucherIds, tallyVersion)
        if (check.checked) {
          duplicateIds = new Set(check.duplicate_ids)
          duplicateDetails = check.details ?? {}
        }
      } catch {
        /* best-effort: proceed without duplicate warnings */
      }
    }
    const totalDuplicates = duplicateIds.size

    let imported = 0
    let failed = 0
    let skipped = 0
    let dupSkipped = 0
    const errors: string[] = []
    // Whether to keep asking about duplicates, always make them, or always skip them.
    let dupPolicy: 'ask' | 'make' | 'skip' = 'ask'

    // Pause the loop until the user answers a duplicate pop-up.
    const promptDuplicate = (voucherId: string) =>
      new Promise<DuplicateChoice>((resolve) => {
        duplicateResolver = resolve
        set({
          pendingDuplicate: {
            voucherId,
            detail: duplicateDetails[voucherId] ?? '',
            totalDuplicates,
          },
        })
      })

    for (let i = 0; i < voucherIds.length; i++) {
      if (cancelRequested) {
        set({ phase: 'cancelled', done: i, imported, failed, skipped, dupSkipped, errors, pendingDuplicate: null })
        toast(`Push cancelled — ${i} of ${total} processed. Anything already imported is kept.`)
        refreshAll()
        return
      }

      const voucherId = voucherIds[i]

      if (duplicateIds.has(voucherId)) {
        if (dupPolicy === 'skip') {
          skipped += 1
          dupSkipped += 1
          set({ phase: 'running', done: i + 1, imported, failed, skipped, dupSkipped })
          continue
        }
        if (dupPolicy === 'ask') {
          const choice = await promptDuplicate(voucherId)
          if (choice === 'cancelAll') {
            cancelRequested = false
            set({ phase: 'cancelled', done: i, imported, failed, skipped, dupSkipped, errors, pendingDuplicate: null })
            toast(`Push cancelled — ${i} of ${total} processed. Anything already imported is kept.`)
            refreshAll()
            return
          }
          if (choice === 'skip' || choice === 'skipAll') {
            if (choice === 'skipAll') dupPolicy = 'skip'
            skipped += 1
            dupSkipped += 1
            set({ phase: 'running', done: i + 1, imported, failed, skipped, dupSkipped })
            continue
          }
          if (choice === 'makeAll') dupPolicy = 'make'
          // 'make' falls through and pushes this entry.
        }
        // dupPolicy === 'make' falls through and pushes this entry.
      }

      // Push the voucher together with the next look-ahead batch in a single
      // request. The backend still sends each voucher to Tally individually and
      // returns a per-voucher status, so every row's result stays exact — but we
      // avoid one browser→engine round-trip (and its Tally pre-flight calls) per
      // voucher, which is what made long pushes slow.
      const batch = [voucherId]
      for (let j = i + 1; j < voucherIds.length && batch.length < PUSH_BATCH_SIZE; j++) {
        if (duplicateIds.has(voucherIds[j])) break // handled by the prompt logic above
        batch.push(voucherIds[j])
      }

      try {
        const res = await vouchersService.importToTally(companyId, batch, tallyVersion, dryRun)
        imported += res.imported_count
        failed   += res.failed_count
        skipped  += res.skipped_count ?? 0
        if (res.errors?.length) errors.push(...res.errors)

        // Apply each voucher's own result. Rows already imported before this run
        // are filtered out server-side, so they are left untouched.
        setVoucherStatuses(
          companyId,
          (res.results ?? []).map((r) => ({
            voucherId: r.voucher_id,
            status: r.status === 'IMPORTED' ? 'IMPORTED' : 'FAILED',
          }))
        )
      } catch (err) {
        const message = err instanceof Error ? err.message : 'Could not reach Tally. Use Download XML instead.'
        set({ phase: 'error', done: i, imported, failed, skipped, dupSkipped, message, errors, pendingDuplicate: null })
        toast.error(message)
        refreshAll()
        return
      }

      i += batch.length - 1
      set({ phase: 'running', done: i + 1, imported, failed, skipped, dupSkipped })
    }

    set({ phase: 'done', done: total, imported, failed, skipped, dupSkipped, errors })
    const dupTail = dupSkipped > 0 ? `, ${dupSkipped} skipped as duplicates` : ''
    if (!dryRun && (failed > 0 || errors.length > 0)) {
      const reason = errors.length > 0 ? errors[0] : 'Tally rejected one or more vouchers.'
      toast.error(`Import finished: ${imported} imported, ${failed} failed${dupTail}. ${reason}`, { duration: 8000 })
    } else if (skipped > 0 && imported === 0 && failed === 0) {
      toast.success(`Nothing new to push — ${skipped} voucher(s) were already imported or skipped as duplicates.`)
    } else {
      const tail = skipped > 0 ? `, ${skipped} skipped` : ''
      toast.success(
        dryRun
          ? `Dry run OK: ${total} voucher(s) validated for Tally`
          : `Import complete: ${imported} imported, ${failed} failed${tail}${dupTail}`
      )
    }
    refreshAll()
  },

  cancelPush() {
    if (get().phase !== 'running') return
    cancelRequested = true
    // If the run is paused on a duplicate prompt, unblock it as a cancel.
    if (duplicateResolver) {
      const resolve = duplicateResolver
      duplicateResolver = null
      set({ pendingDuplicate: null })
      resolve('cancelAll')
    }
  },

  resolveDuplicate(choice) {
    const resolve = duplicateResolver
    duplicateResolver = null
    set({ pendingDuplicate: null })
    resolve?.(choice)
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
