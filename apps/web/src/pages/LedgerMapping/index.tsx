import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Trash2, Sparkles, Search, Pencil, Check, X, Info, Loader2, ArrowRight, BookOpen, Wand2 } from 'lucide-react'
import { clsx } from 'clsx'
import toast from 'react-hot-toast'
import { api } from '../../services/api'
import { transactionsService } from '../../services/transactions'
import { useAppStore } from '../../store/appStore'
import { PageHeader, SectionCard, StatCard, EmptyState } from '../../components/ui'

interface Ledger {
  id: string
  ledger_name: string
  parent_group: string
}

interface MappingRule {
  id: string
  narration_pattern: string
  ledger_id: string
  ledger_name: string
  confidence: number
}

const PARENT_GROUPS = [
  'Bank Accounts',
  'Cash-in-Hand',
  'Indirect Expenses',
  'Direct Expenses',
  'Indirect Incomes',
  'Direct Incomes',
  'Sales Accounts',
  'Purchase Accounts',
  'Sundry Creditors',
  'Sundry Debtors',
  'Suspense A/c',
]

const CONFIDENCE_OPTIONS = [
  { value: 100, label: '100% — exact keyword' },
  { value: 90, label: '90% — strong match' },
  { value: 75, label: '75% — likely match' },
  { value: 50, label: '50% — needs review' },
]

function groupBadge(group: string) {
  const g = (group || '').toLowerCase()
  if (g.includes('bank')) return 'badge bg-sky-50 text-sky-700 ring-sky-600/20'
  if (g.includes('cash')) return 'badge bg-emerald-50 text-emerald-700 ring-emerald-600/20'
  if (g.includes('expense')) return 'badge bg-amber-50 text-amber-700 ring-amber-600/20'
  if (g.includes('income')) return 'badge bg-teal-50 text-teal-700 ring-teal-600/20'
  if (g.includes('sales')) return 'badge bg-violet-50 text-violet-700 ring-violet-600/20'
  if (g.includes('purchase')) return 'badge bg-rose-50 text-rose-700 ring-rose-600/20'
  if (g.includes('debtor')) return 'badge bg-indigo-50 text-indigo-700 ring-indigo-600/20'
  if (g.includes('creditor')) return 'badge bg-fuchsia-50 text-fuchsia-700 ring-fuchsia-600/20'
  return 'badge badge-gray'
}

function confidenceBadge(value: number) {
  return clsx('badge', {
    'badge-green': value >= 90,
    'badge-yellow': value >= 70 && value < 90,
    'badge-red': value < 70,
  })
}

export default function LedgerMapping() {
  const { activeCompany } = useAppStore()
  const queryClient = useQueryClient()

  const [tab, setTab] = useState<'RULES' | 'LEDGERS'>('RULES')

  const [ruleSearch, setRuleSearch] = useState('')
  const [ledgerSearch, setLedgerSearch] = useState('')
  const [groupFilter, setGroupFilter] = useState('ALL')

  const [pattern, setPattern] = useState('')
  const [selectedLedgerId, setSelectedLedgerId] = useState('')
  const [confidence, setConfidence] = useState(100)

  const [ledgerName, setLedgerName] = useState('')
  const [parentGroup, setParentGroup] = useState('Indirect Expenses')

  const [editingId, setEditingId] = useState<string | null>(null)
  const [editPattern, setEditPattern] = useState('')
  const [editLedgerId, setEditLedgerId] = useState('')
  const [editConfidence, setEditConfidence] = useState(100)

  const [applying, setApplying] = useState(false)

  const { data: ledgers = [], isLoading: loadingLedgers } = useQuery<Ledger[]>({
    queryKey: ['ledgers', activeCompany?.id],
    queryFn: () =>
      api.get('/ledgers', { params: activeCompany ? { company_id: activeCompany.id } : undefined }).then((r) => r.data.data ?? []),
    enabled: !!activeCompany,
  })

  const { data: mappings = [], isLoading: loadingMappings } = useQuery<MappingRule[]>({
    queryKey: ['mappings', activeCompany?.id],
    queryFn: () =>
      api.get('/mappings', { params: activeCompany ? { company_id: activeCompany.id } : undefined }).then((r) => r.data.data ?? []),
    enabled: !!activeCompany,
  })

  // How many rules point at each ledger — shown on the ledger cards so it's obvious
  // which ledgers are safe to delete.
  const usageByLedger = useMemo(() => {
    const counts: Record<string, number> = {}
    for (const r of mappings) counts[r.ledger_id] = (counts[r.ledger_id] || 0) + 1
    return counts
  }, [mappings])

  const groups = useMemo(() => {
    const set = new Set(ledgers.map((l) => l.parent_group || 'Uncategorised'))
    return Array.from(set).sort()
  }, [ledgers])

  const filteredRules = useMemo(() => {
    const q = ruleSearch.trim().toLowerCase()
    if (!q) return mappings
    return mappings.filter(
      (r) => r.narration_pattern.toLowerCase().includes(q) || (r.ledger_name || '').toLowerCase().includes(q)
    )
  }, [mappings, ruleSearch])

  const filteredLedgers = useMemo(() => {
    const q = ledgerSearch.trim().toLowerCase()
    return ledgers.filter((l) => {
      if (groupFilter !== 'ALL' && (l.parent_group || 'Uncategorised') !== groupFilter) return false
      if (!q) return true
      return l.ledger_name.toLowerCase().includes(q) || (l.parent_group || '').toLowerCase().includes(q)
    })
  }, [ledgers, ledgerSearch, groupFilter])

  const handleAddLedger = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!activeCompany || !ledgerName.trim()) return
    try {
      await api.post('/ledgers', {
        company_id: activeCompany.id,
        ledger_name: ledgerName.trim(),
        parent_group: parentGroup,
      })
      setLedgerName('')
      toast.success('Ledger created')
      queryClient.invalidateQueries({ queryKey: ['ledgers'] })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to create ledger')
    }
  }

  const handleDeleteLedger = async (ledger: Ledger) => {
    const used = usageByLedger[ledger.id] || 0
    if (used > 0) {
      toast.error(
        `'${ledger.ledger_name}' is used by ${used} mapping rule(s). Reassign or delete those rules first.`
      )
      return
    }
    if (!window.confirm(`Delete ledger '${ledger.ledger_name}'? This cannot be undone.`)) return
    try {
      await api.delete(`/ledgers/${ledger.id}`)
      toast.success('Ledger deleted')
      queryClient.invalidateQueries({ queryKey: ['ledgers'] })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to delete ledger')
    }
  }

  const handleAddRule = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!activeCompany || !pattern.trim() || !selectedLedgerId) return
    try {
      await api.post('/mappings', {
        company_id: activeCompany.id,
        narration_pattern: pattern.trim(),
        ledger_id: selectedLedgerId,
        confidence,
      })
      setPattern('')
      setSelectedLedgerId('')
      setConfidence(100)
      toast.success('Mapping rule added')
      queryClient.invalidateQueries({ queryKey: ['mappings'] })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to add rule')
    }
  }

  const startEdit = (rule: MappingRule) => {
    setEditingId(rule.id)
    setEditPattern(rule.narration_pattern)
    setEditLedgerId(rule.ledger_id)
    setEditConfidence(rule.confidence)
  }

  const cancelEdit = () => setEditingId(null)

  const handleSaveEdit = async (id: string) => {
    if (!editPattern.trim() || !editLedgerId) {
      toast.error('Pattern and ledger are required.')
      return
    }
    try {
      await api.patch(`/mappings/${id}`, {
        narration_pattern: editPattern.trim(),
        ledger_id: editLedgerId,
        confidence: editConfidence,
      })
      setEditingId(null)
      toast.success('Rule updated')
      queryClient.invalidateQueries({ queryKey: ['mappings'] })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to update rule')
    }
  }

  const handleDeleteRule = async (rule: MappingRule) => {
    if (!window.confirm(`Delete the rule for '${rule.narration_pattern}'?`)) return
    try {
      await api.delete(`/mappings/${rule.id}`)
      if (editingId === rule.id) setEditingId(null)
      toast.success('Rule removed')
      queryClient.invalidateQueries({ queryKey: ['mappings'] })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to remove rule')
    }
  }

  const handleApplyRules = async () => {
    if (!activeCompany) return
    setApplying(true)
    try {
      const res = await transactionsService.autoClassify(activeCompany.id, false)
      toast.success(`Applied rules to ${res.updated} transaction(s)`)
      queryClient.invalidateQueries({ queryKey: ['transactions'] })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to apply rules')
    } finally {
      setApplying(false)
    }
  }

  if (!activeCompany) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Workspace"
          title="Ledgers & Automation Rules"
          description="Manage Tally ledgers and auto-classification rules for bank narrations."
          icon={BookOpen}
        />
        <EmptyState
          icon={Info}
          title="No company selected"
          description="Select a company to manage its ledgers and mapping rules."
          action={
            <Link to="/settings" className="btn-primary">
              Go to Settings
              <ArrowRight className="h-4 w-4" />
            </Link>
          }
        />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Workspace"
        title="Ledgers & Automation Rules"
        description={
          <>
            Auto-classify bank narrations for{' '}
            <span className="font-medium text-slate-700">{activeCompany.name}</span> by mapping keywords to Tally
            ledgers.
          </>
        }
        icon={BookOpen}
        actions={
          <button onClick={handleApplyRules} disabled={applying || mappings.length === 0} className="btn-secondary">
            {applying ? <Loader2 className="h-4 w-4 animate-spin text-brand-600" /> : <Sparkles className="h-4 w-4 text-brand-600" />}
            Apply Rules to Transactions
          </button>
        }
      />

      {/* Stat strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard label="Mapping rules" value={mappings.length} icon={Wand2} tone="brand" hint="Keyword → ledger automations" />
        <StatCard label="Tally ledgers" value={ledgers.length} icon={BookOpen} tone="violet" hint="Available for classification" />
        <StatCard
          label="Ledgers used by rules"
          value={Object.keys(usageByLedger).length}
          icon={Check}
          tone="emerald"
          hint="Referenced by at least one rule"
        />
      </div>

      {/* Tabs */}
      <div className="inline-flex w-full rounded-xl border border-slate-200 bg-slate-50 p-1 sm:w-auto">
        {([
          { key: 'RULES', label: 'Automation Rules', count: mappings.length },
          { key: 'LEDGERS', label: 'Tally Ledgers', count: ledgers.length },
        ] as const).map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={clsx(
              'flex flex-1 items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-all duration-150',
              tab === t.key
                ? 'bg-white text-brand-700 shadow-xs'
                : 'text-slate-500 hover:text-slate-800'
            )}
          >
            {t.label}
            <span
              className={clsx(
                'rounded-full px-2 py-0.5 text-xs tabular-nums',
                tab === t.key ? 'bg-brand-50 text-brand-600' : 'bg-slate-200/70 text-slate-500'
              )}
            >
              {t.count}
            </span>
          </button>
        ))}
      </div>

      {/* RULES TAB */}
      {tab === 'RULES' && (
        <div className="space-y-6">
          <SectionCard
            icon={Plus}
            title="Add a mapping rule"
            description="Map a narration keyword to a ledger. Rules run automatically during import."
          >
            <div className="mb-4 flex items-start gap-2 rounded-xl bg-brand-50/60 px-3 py-2.5 text-xs text-brand-700">
              <Info className="mt-0.5 h-3.5 w-3.5 flex-shrink-0" />
              <span>
                A rule looks for its keyword inside the bank narration and suggests the mapped ledger. When several rules
                match, the one with the highest confidence wins.
              </span>
            </div>
            <form onSubmit={handleAddRule} className="grid grid-cols-1 gap-3 md:grid-cols-4">
              <div className="md:col-span-1">
                <label htmlFor="rule-pattern" className="label">Keyword / pattern</label>
                <input
                  id="rule-pattern"
                  type="text"
                  placeholder="e.g. SWIGGY"
                  value={pattern}
                  onChange={(e) => setPattern(e.target.value)}
                  className="input"
                  required
                />
              </div>
              <div className="md:col-span-1">
                <label htmlFor="rule-ledger" className="label">Mapped ledger</label>
                <select
                  id="rule-ledger"
                  value={selectedLedgerId}
                  onChange={(e) => setSelectedLedgerId(e.target.value)}
                  className="input"
                  required
                >
                  <option value="">Select ledger…</option>
                  {ledgers.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.ledger_name}{l.parent_group ? `  ·  ${l.parent_group}` : ''}
                    </option>
                  ))}
                </select>
              </div>
              <div className="md:col-span-1">
                <label htmlFor="rule-confidence" className="label">Confidence</label>
                <select
                  id="rule-confidence"
                  value={confidence}
                  onChange={(e) => setConfidence(Number(e.target.value))}
                  className="input"
                >
                  {CONFIDENCE_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>{o.label}</option>
                  ))}
                </select>
              </div>
              <div className="flex items-end">
                <button type="submit" disabled={ledgers.length === 0} className="btn-primary w-full">
                  <Plus className="h-4 w-4" />
                  Add Rule
                </button>
              </div>
            </form>
            {ledgers.length === 0 && (
              <p className="mt-3 text-xs text-amber-600">Add a ledger first (see the Tally Ledgers tab) before creating rules.</p>
            )}
          </SectionCard>

          <div className="card-flush">
            <div className="flex flex-col gap-3 border-b border-slate-100 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="section-title">Active mapping rules</h2>
                <p className="section-subtitle mt-0.5">
                  {filteredRules.length} of {mappings.length} rule(s)
                </p>
              </div>
              <div className="relative w-full sm:w-72">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  value={ruleSearch}
                  onChange={(e) => setRuleSearch(e.target.value)}
                  placeholder="Search by keyword or ledger…"
                  aria-label="Search mapping rules"
                  className="input pl-9"
                />
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Narration pattern</th>
                    <th>Mapped ledger</th>
                    <th>Confidence</th>
                    <th className="text-right">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {loadingMappings &&
                    Array.from({ length: 3 }).map((_, i) => (
                      <tr key={i}>
                        {Array.from({ length: 4 }).map((__, j) => (
                          <td key={j}>
                            <div className="skeleton h-4 w-full max-w-[140px]" />
                          </td>
                        ))}
                      </tr>
                    ))}
                  {!loadingMappings && filteredRules.length === 0 && (
                    <tr>
                      <td colSpan={4} className="py-0">
                        <EmptyState
                          icon={Wand2}
                          title={mappings.length === 0 ? 'No automation rules yet' : 'No rules match your search'}
                          description={
                            mappings.length === 0
                              ? 'Add your first rule above to start auto-classifying narrations.'
                              : 'Try a different keyword or clear the search.'
                          }
                        />
                      </td>
                    </tr>
                  )}
                  {filteredRules.map((rule) => {
                    const isEditing = editingId === rule.id
                    return (
                      <tr key={rule.id} className={clsx(isEditing && 'bg-brand-50/40')}>
                        <td>
                          {isEditing ? (
                            <input
                              type="text"
                              value={editPattern}
                              onChange={(e) => setEditPattern(e.target.value)}
                              aria-label="Edit pattern"
                              className="input w-full font-mono text-xs"
                            />
                          ) : (
                            <span className="font-mono text-xs font-medium text-slate-800">{rule.narration_pattern}</span>
                          )}
                        </td>
                        <td>
                          {isEditing ? (
                            <select value={editLedgerId} onChange={(e) => setEditLedgerId(e.target.value)} aria-label="Edit ledger" className="input w-full">
                              {ledgers.map((l) => (
                                <option key={l.id} value={l.id}>{l.ledger_name}</option>
                              ))}
                            </select>
                          ) : (
                            <span className="text-slate-700">{rule.ledger_name}</span>
                          )}
                        </td>
                        <td>
                          {isEditing ? (
                            <select
                              value={editConfidence}
                              onChange={(e) => setEditConfidence(Number(e.target.value))}
                              aria-label="Edit confidence"
                              className="input w-full"
                            >
                              {CONFIDENCE_OPTIONS.map((o) => (
                                <option key={o.value} value={o.value}>{o.label}</option>
                              ))}
                            </select>
                          ) : (
                            <span className={confidenceBadge(rule.confidence)}>{rule.confidence}%</span>
                          )}
                        </td>
                        <td>
                          <div className="flex items-center justify-end gap-1">
                            {isEditing ? (
                              <>
                                <button
                                  onClick={() => handleSaveEdit(rule.id)}
                                  className="grid h-8 w-8 place-items-center rounded-lg text-emerald-600 transition-colors hover:bg-emerald-50"
                                  aria-label="Save rule"
                                  title="Save"
                                >
                                  <Check className="h-4 w-4" />
                                </button>
                                <button
                                  onClick={cancelEdit}
                                  className="grid h-8 w-8 place-items-center rounded-lg text-slate-400 transition-colors hover:bg-slate-100"
                                  aria-label="Cancel edit"
                                  title="Cancel"
                                >
                                  <X className="h-4 w-4" />
                                </button>
                              </>
                            ) : (
                              <>
                                <button
                                  onClick={() => startEdit(rule)}
                                  className="grid h-8 w-8 place-items-center rounded-lg text-slate-400 transition-colors hover:bg-brand-50 hover:text-brand-600"
                                  aria-label="Edit rule"
                                  title="Edit rule"
                                >
                                  <Pencil className="h-4 w-4" />
                                </button>
                                <button
                                  onClick={() => handleDeleteRule(rule)}
                                  className="grid h-8 w-8 place-items-center rounded-lg text-slate-400 transition-colors hover:bg-rose-50 hover:text-rose-600"
                                  aria-label="Delete rule"
                                  title="Delete rule"
                                >
                                  <Trash2 className="h-4 w-4" />
                                </button>
                              </>
                            )}
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* LEDGERS TAB */}
      {tab === 'LEDGERS' && (
        <div className="space-y-6">
          <SectionCard icon={Plus} title="Add a Tally ledger" description="Create ledgers and assign them to a Tally parent group.">
            <form onSubmit={handleAddLedger} className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label htmlFor="ledger-name" className="label">Ledger name</label>
                <input
                  id="ledger-name"
                  type="text"
                  placeholder="e.g. Office Expenses"
                  value={ledgerName}
                  onChange={(e) => setLedgerName(e.target.value)}
                  className="input"
                  required
                />
              </div>
              <div>
                <label htmlFor="ledger-group" className="label">Parent group</label>
                <select
                  id="ledger-group"
                  value={parentGroup}
                  onChange={(e) => setParentGroup(e.target.value)}
                  className="input"
                >
                  {PARENT_GROUPS.map((g) => (
                    <option key={g} value={g}>{g}</option>
                  ))}
                </select>
              </div>
              <div className="flex items-end">
                <button type="submit" className="btn-primary w-full">
                  <Plus className="h-4 w-4" />
                  Add Ledger
                </button>
              </div>
            </form>
          </SectionCard>

          <SectionCard
            title={`Ledgers (${filteredLedgers.length})`}
            description="Ledgers referenced by a rule cannot be deleted until the rule is removed."
          >
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div className="relative w-full sm:w-64">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  value={ledgerSearch}
                  onChange={(e) => setLedgerSearch(e.target.value)}
                  placeholder="Search ledgers…"
                  aria-label="Search ledgers"
                  className="input pl-9"
                />
              </div>
              <select
                value={groupFilter}
                onChange={(e) => setGroupFilter(e.target.value)}
                aria-label="Filter by parent group"
                className="input sm:w-52"
              >
                <option value="ALL">All groups</option>
                {groups.map((g) => (
                  <option key={g} value={g}>{g}</option>
                ))}
              </select>
            </div>

            {loadingLedgers && (
              <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {Array.from({ length: 6 }).map((_, i) => (
                  <div key={i} className="rounded-xl border border-slate-200 px-3 py-2.5">
                    <div className="skeleton h-4 w-2/3" />
                    <div className="skeleton mt-2 h-3 w-1/3" />
                  </div>
                ))}
              </div>
            )}

            {!loadingLedgers && ledgers.length === 0 && (
              <div className="mt-4">
                <EmptyState
                  icon={BookOpen}
                  title="No ledgers yet"
                  description="Add one above, or sync them from Tally in Settings."
                />
              </div>
            )}

            {!loadingLedgers && ledgers.length > 0 && filteredLedgers.length === 0 && (
              <div className="mt-4">
                <EmptyState icon={Search} title="No ledgers match your filters" description="Try a different search or reset the group filter." />
              </div>
            )}

            {!loadingLedgers && filteredLedgers.length > 0 && (
              <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {filteredLedgers.map((l) => {
                  const used = usageByLedger[l.id] || 0
                  return (
                    <div
                      key={l.id}
                      className="flex items-center justify-between gap-2 rounded-xl border border-slate-200 px-3 py-2.5 transition-colors hover:border-slate-300 hover:bg-slate-50/60"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-slate-800">{l.ledger_name}</p>
                        <div className="mt-1 flex items-center gap-2">
                          <span className={groupBadge(l.parent_group)}>{l.parent_group || 'Uncategorised'}</span>
                          {used > 0 && (
                            <span className="text-[11px] tabular-nums text-slate-400">{used} rule(s)</span>
                          )}
                        </div>
                      </div>
                      <button
                        onClick={() => handleDeleteLedger(l)}
                        className={clsx(
                          'grid h-8 w-8 shrink-0 place-items-center rounded-lg transition-colors',
                          used > 0
                            ? 'text-slate-300 hover:bg-amber-50 hover:text-amber-600'
                            : 'text-slate-300 hover:bg-rose-50 hover:text-rose-500'
                        )}
                        aria-label={`Delete ${l.ledger_name}`}
                        title={used > 0 ? `Used by ${used} rule(s) — reassign them first` : 'Delete ledger'}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  )
                })}
              </div>
            )}
          </SectionCard>
        </div>
      )}
    </div>
  )
}
