import { useEffect, useRef, useState } from 'react'
import { AlertCircle, Loader2, Lock, X } from 'lucide-react'

interface PasswordPromptProps {
  open: boolean
  filename: string
  submitting?: boolean
  error?: string | null
  onSubmit: (password: string) => void
  onCancel: () => void
}

/**
 * Modal, non-blocking password dialog shown when a bank statement is detected to
 * be password-protected. The typed password lives only in this component's local
 * state and is cleared the moment the dialog closes — it is never stored in the
 * parent, in the app store, in localStorage, or sent anywhere except the single
 * unlock request.
 */
export default function PasswordPrompt({
  open,
  filename,
  submitting = false,
  error = null,
  onSubmit,
  onCancel,
}: PasswordPromptProps) {
  const [password, setPassword] = useState('')
  const panelRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  // Clear the captured password whenever the dialog closes, and focus the field
  // when it opens.
  useEffect(() => {
    if (!open) {
      setPassword('')
      return
    }
    inputRef.current?.focus()
  }, [open])

  // Escape cancels; Tab is trapped inside the dialog.
  useEffect(() => {
    if (!open) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        onCancel()
        return
      }
      if (e.key === 'Tab' && panelRef.current) {
        const focusable = panelRef.current.querySelectorAll<HTMLElement>(
          'button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])'
        )
        if (focusable.length === 0) return
        const first = focusable[0]
        const last = focusable[focusable.length - 1]
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault()
          last.focus()
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault()
          first.focus()
        }
      }
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [open, onCancel])

  if (!open) return null

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!password || submitting) return
    onSubmit(password)
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="password-prompt-title"
      aria-describedby="password-prompt-desc"
    >
      <div className="absolute inset-0 bg-slate-900/40 backdrop-blur-sm" />

      <div
        ref={panelRef}
        className="relative z-10 w-full max-w-md overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl"
      >
        <div className="flex items-start gap-3 border-b border-slate-100 p-5">
          <span className="mt-0.5 grid h-10 w-10 shrink-0 place-items-center rounded-full bg-brand-50 text-brand-600">
            <Lock className="h-5 w-5" />
          </span>
          <div className="min-w-0 flex-1">
            <h2 id="password-prompt-title" className="text-base font-semibold text-slate-900">
              Password required
            </h2>
            <p id="password-prompt-desc" className="mt-0.5 text-sm text-slate-500">
              <span className="break-words font-medium text-slate-700">{filename}</span> is
              password-protected. Enter the password to open it and continue.
            </p>
          </div>
          <button
            type="button"
            onClick={onCancel}
            className="grid h-8 w-8 shrink-0 place-items-center rounded-lg text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700"
            aria-label="Cancel password entry"
            title="Cancel"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 p-5">
          <div>
            <label htmlFor="file-password" className="label">
              File password
            </label>
            <input
              id="file-password"
              ref={inputRef}
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="off"
              autoFocus
              disabled={submitting}
              className="input"
              placeholder="Enter the file's password"
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? 'password-prompt-desc password-prompt-error' : 'password-prompt-desc'}
            />
          </div>

          {error && (
            <p
              id="password-prompt-error"
              role="alert"
              className="flex items-start gap-2 rounded-lg bg-rose-50 px-3 py-2 text-sm font-medium text-rose-700"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </p>
          )}

          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <button type="button" onClick={onCancel} disabled={submitting} className="btn-secondary">
              Cancel
            </button>
            <button type="submit" disabled={submitting || !password} className="btn-primary">
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Unlocking…
                </>
              ) : (
                'Unlock & process'
              )}
            </button>
          </div>

          <p className="text-xs text-slate-400">
            The password is used only to open this file in memory — it is never saved.
          </p>
        </form>
      </div>
    </div>
  )
}
