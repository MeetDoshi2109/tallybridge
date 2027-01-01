import { AlertTriangle, Copy, SkipForward, Layers, Ban, X } from 'lucide-react'
import { usePushStore } from '../store/pushStore'

/**
 * Pop-up shown when the push is about to create an entry that already exists in
 * Tally (same date, same party, same amount). The run is paused until the user
 * picks one of the five options. Rendered from MainLayout so it stays on screen
 * regardless of which page is open.
 */
export default function DuplicatePrompt() {
  const pending = usePushStore((s) => s.pendingDuplicate)
  const resolveDuplicate = usePushStore((s) => s.resolveDuplicate)

  if (!pending) return null

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true">
      <div className="absolute inset-0 bg-slate-900/40 backdrop-blur-sm" />

      <div className="relative z-10 w-full max-w-lg overflow-hidden rounded-2xl border border-amber-200 bg-white shadow-2xl">
        <div className="flex items-start gap-3 border-b border-slate-100 p-5">
          <span className="mt-0.5 grid h-10 w-10 shrink-0 place-items-center rounded-full bg-amber-50 text-amber-600">
            <AlertTriangle className="h-5 w-5" />
          </span>
          <div className="min-w-0 flex-1">
            <h2 className="text-base font-semibold text-slate-900">This entry already exists in Tally</h2>
            <p className="mt-0.5 text-sm text-slate-500">
              An entry with the same date, party and amount is already present
              {pending.totalDuplicates > 1 ? ` (${pending.totalDuplicates} duplicates in this push)` : ''}.
            </p>
            {pending.detail && (
              <p className="mt-2 rounded-lg bg-slate-50 px-3 py-2 text-sm font-medium text-slate-700">
                {pending.detail}
              </p>
            )}
          </div>
          <button
            onClick={() => resolveDuplicate('cancelAll')}
            className="grid h-8 w-8 shrink-0 place-items-center rounded-lg text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700"
            aria-label="Cancel all pushes"
            title="Cancel all pushes"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex flex-col gap-2 p-5">
          <button
            onClick={() => resolveDuplicate('make')}
            className="flex items-center gap-3 rounded-xl border border-slate-200 px-4 py-3 text-left transition-colors hover:border-brand-300 hover:bg-brand-50"
          >
            <Copy className="h-4 w-4 shrink-0 text-brand-600" />
            <span>
              <span className="block text-sm font-semibold text-slate-800">Make a duplicate</span>
              <span className="block text-xs text-slate-500">Push this entry anyway.</span>
            </span>
          </button>

          <button
            onClick={() => resolveDuplicate('skip')}
            className="flex items-center gap-3 rounded-xl border border-slate-200 px-4 py-3 text-left transition-colors hover:border-slate-300 hover:bg-slate-50"
          >
            <SkipForward className="h-4 w-4 shrink-0 text-slate-500" />
            <span>
              <span className="block text-sm font-semibold text-slate-800">Skip this entry</span>
              <span className="block text-xs text-slate-500">Leave this one out and keep going.</span>
            </span>
          </button>

          <button
            onClick={() => resolveDuplicate('skipAll')}
            className="flex items-center gap-3 rounded-xl border border-slate-200 px-4 py-3 text-left transition-colors hover:border-slate-300 hover:bg-slate-50"
          >
            <Layers className="h-4 w-4 shrink-0 text-slate-500" />
            <span>
              <span className="block text-sm font-semibold text-slate-800">Skip all duplicates</span>
              <span className="block text-xs text-slate-500">Skip this and every other duplicate in this push.</span>
            </span>
          </button>

          <button
            onClick={() => resolveDuplicate('makeAll')}
            className="flex items-center gap-3 rounded-xl border border-slate-200 px-4 py-3 text-left transition-colors hover:border-brand-300 hover:bg-brand-50"
          >
            <Copy className="h-4 w-4 shrink-0 text-brand-600" />
            <span>
              <span className="block text-sm font-semibold text-slate-800">Make all duplicates</span>
              <span className="block text-xs text-slate-500">Push this and every other duplicate in this push.</span>
            </span>
          </button>

          <button
            onClick={() => resolveDuplicate('cancelAll')}
            className="flex items-center gap-3 rounded-xl border border-rose-200 bg-rose-50/50 px-4 py-3 text-left transition-colors hover:border-rose-300 hover:bg-rose-50"
          >
            <Ban className="h-4 w-4 shrink-0 text-rose-600" />
            <span>
              <span className="block text-sm font-semibold text-rose-700">Cancel all pushes</span>
              <span className="block text-xs text-rose-500">Stop the whole run now.</span>
            </span>
          </button>
        </div>
      </div>
    </div>
  )
}
