import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Loader2, type LucideIcon } from 'lucide-react'
import { clsx } from 'clsx'

/* ----------------------------------------------------------------- Header */

export function PageHeader({
  title,
  description,
  eyebrow,
  icon: Icon,
  actions,
}: {
  title: string
  description?: ReactNode
  eyebrow?: string
  icon?: LucideIcon
  actions?: ReactNode
}) {
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex items-start gap-3.5">
        {Icon && (
          <span className="hidden h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-indigo-600 text-white shadow-glow sm:flex">
            <Icon className="h-5 w-5" />
          </span>
        )}
        <div className="min-w-0">
          {eyebrow && <p className="eyebrow mb-1">{eyebrow}</p>}
          <h1 className="page-title">{title}</h1>
          {description && <p className="page-subtitle">{description}</p>}
        </div>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2.5">{actions}</div>}
    </div>
  )
}

/* ---------------------------------------------------------- Section card */

export function SectionCard({
  title,
  description,
  actions,
  icon: Icon,
  children,
  className,
}: {
  title?: string
  description?: string
  actions?: ReactNode
  icon?: LucideIcon
  children: ReactNode
  className?: string
}) {
  return (
    <section className={clsx('card', className)}>
      {(title || actions) && (
        <div className="mb-4 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            {Icon && (
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-500">
                <Icon className="h-4 w-4" />
              </span>
            )}
            <div>
              {title && <h2 className="section-title">{title}</h2>}
              {description && <p className="section-subtitle mt-0.5">{description}</p>}
            </div>
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  )
}

/* -------------------------------------------------------------- Stat card */

const STAT_TONES: Record<string, string> = {
  brand: 'bg-brand-50 text-brand-600 ring-brand-600/15',
  violet: 'bg-violet-50 text-violet-600 ring-violet-600/15',
  emerald: 'bg-emerald-50 text-emerald-600 ring-emerald-600/15',
  amber: 'bg-amber-50 text-amber-600 ring-amber-600/15',
  rose: 'bg-rose-50 text-rose-600 ring-rose-600/15',
  sky: 'bg-sky-50 text-sky-600 ring-sky-600/15',
}

export function StatCard({
  label,
  value,
  hint,
  icon: Icon,
  tone = 'brand',
  href,
  className,
}: {
  label: string
  value: ReactNode
  hint?: ReactNode
  icon?: LucideIcon
  tone?: keyof typeof STAT_TONES
  href?: string
  className?: string
}) {
  const body = (
    <div className={clsx('card card-hover p-5', className)}>
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</span>
        {Icon && (
          <span className={clsx('flex h-9 w-9 items-center justify-center rounded-lg ring-1 ring-inset', STAT_TONES[tone])}>
            <Icon className="h-4 w-4" />
          </span>
        )}
      </div>
      <p className="mt-3 text-3xl font-bold tabular-nums tracking-tight text-slate-900">{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-400">{hint}</p>}
    </div>
  )

  return href ? (
    <Link to={href} className="block focus:outline-none">
      {body}
    </Link>
  ) : (
    body
  )
}

/* ------------------------------------------------------------ Empty state */

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
  className,
}: {
  icon?: LucideIcon
  title: string
  description?: ReactNode
  action?: ReactNode
  className?: string
}) {
  return (
    <div className={clsx('empty-state', className)}>
      {Icon && (
        <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-100 text-slate-400">
          <Icon className="h-6 w-6" />
        </span>
      )}
      <p className="mt-1 text-sm font-semibold text-slate-700">{title}</p>
      {description && <p className="max-w-md text-sm text-slate-400">{description}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  )
}

/* ---------------------------------------------------------------- Spinner */

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={clsx('h-4 w-4 animate-spin', className)} />
}
