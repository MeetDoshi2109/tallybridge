import { useEffect, useMemo, useRef, useState } from 'react'
import { ChevronDown, Search } from 'lucide-react'
import { clsx } from 'clsx'

export interface PickerOption {
  name: string
  group?: string
}

/**
 * Searchable single-select used wherever a ledger (or bank) has to be chosen.
 *
 * A plain <select> is unusable once a Tally chart of accounts has hundreds of
 * ledgers, so this renders a text box that filters the options as you type and
 * a dropdown of the matches. With `allowCustom`, a name that is not in the list
 * can still be committed by pressing Enter.
 */
export default function LedgerPicker({
  value,
  onChange,
  options,
  placeholder = 'Search…',
  emptyLabel = 'Select…',
  disabled = false,
  allowCustom = false,
  ariaLabel,
  className,
}: {
  value: string
  onChange: (value: string) => void
  options: PickerOption[]
  placeholder?: string
  emptyLabel?: string
  disabled?: boolean
  allowCustom?: boolean
  ariaLabel?: string
  className?: string
}) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [highlight, setHighlight] = useState(0)
  const wrapRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onDocMouseDown = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onDocMouseDown)
    return () => document.removeEventListener('mousedown', onDocMouseDown)
  }, [open])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return options
    return options.filter(
      (o) => o.name.toLowerCase().includes(q) || (o.group ?? '').toLowerCase().includes(q)
    )
  }, [options, query])

  const commit = (name: string) => {
    onChange(name)
    setOpen(false)
    setQuery('')
  }

  return (
    <div ref={wrapRef} className={clsx('relative', className)}>
      <div className="relative">
        <Search className="pointer-events-none absolute left-2.5 top-1/2 z-10 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
        {open ? (
          <input
            type="text"
            autoFocus
            value={query}
            onChange={(e) => {
              setQuery(e.target.value)
              setHighlight(0)
            }}
            onKeyDown={(e) => {
              if (e.key === 'ArrowDown') {
                e.preventDefault()
                setHighlight((h) => Math.min(h + 1, Math.max(filtered.length - 1, 0)))
              } else if (e.key === 'ArrowUp') {
                e.preventDefault()
                setHighlight((h) => Math.max(h - 1, 0))
              } else if (e.key === 'Enter') {
                e.preventDefault()
                if (filtered[highlight]) commit(filtered[highlight].name)
                else if (allowCustom && query.trim()) commit(query.trim())
              } else if (e.key === 'Escape') {
                setOpen(false)
              }
            }}
            placeholder={placeholder}
            disabled={disabled}
            aria-label={ariaLabel}
            className="input w-full pl-8 pr-7"
          />
        ) : (
          // Closed state is a button (not a single-line input) so the full ledger
          // name wraps and stays readable instead of being clipped to the width.
          <button
            type="button"
            onClick={() => {
              if (disabled) return
              setQuery('')
              setHighlight(0)
              setOpen(true)
            }}
            disabled={disabled}
            aria-label={ariaLabel}
            title={value || undefined}
            className="input flex min-h-[2.5rem] w-full items-center pl-8 pr-7 text-left"
          >
            <span className={clsx('w-full whitespace-normal break-words leading-snug', !value && 'text-slate-400')}>
              {value || emptyLabel}
            </span>
          </button>
        )}
        <ChevronDown className="pointer-events-none absolute right-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
      </div>
      {open && (
        <div className="absolute z-30 mt-1 max-h-64 w-full overflow-auto rounded-xl border border-slate-200 bg-white py-1 shadow-pop">
          {filtered.length === 0 && (
            <div className="px-3 py-2 text-xs text-slate-400">
              {allowCustom ? `Press Enter to use “${query}”` : 'No matching ledger'}
            </div>
          )}
          {filtered.map((o, i) => (
            <button
              type="button"
              key={`${o.name}-${i}`}
              onMouseDown={(e) => {
                e.preventDefault()
                commit(o.name)
              }}
              onMouseEnter={() => setHighlight(i)}
              className={clsx(
                'flex w-full items-center justify-between gap-2 px-3 py-1.5 text-left text-xs',
                i === highlight ? 'bg-brand-50 text-brand-700' : 'text-slate-700 hover:bg-slate-50'
              )}
            >
              <span className="truncate font-medium" title={o.name}>{o.name}</span>
              {o.group && <span className="shrink-0 text-[10px] text-slate-400">{o.group}</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
