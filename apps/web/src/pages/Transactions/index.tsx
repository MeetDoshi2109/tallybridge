import { useState, useMemo, useEffect, useRef, Fragment } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, X, Trash2, Search, FilePlus2, Sparkles, Download, Eye, EyeOff, Layers, List, Zap, ChevronDown, FileText, FileSpreadsheet, FileJson, Loader2, Info, RefreshCw } from 'lucide-react'
import toast from 'react-hot-toast'
import { clsx } from 'clsx'
import { transactionsService, Transaction, PartyGroup } from '../../services/transactions'
import { filesService, UploadedFile } from '../../services/files'
import { useAppStore } from '../../store/appStore'
import { api } from '../../services/api'
import { PageHeader, EmptyState } from '../../components/ui'
import LedgerPicker from '../../components/LedgerPicker'

function statusBadge(status: string) {
  return clsx('badge', {
    'badge-yellow': status === 'PENDING',
    'badge-green': status === 'APPROVED',
    'badge-red': status === 'REJECTED',
  })
}

function voucherBadge(vtype: string) {
  if (vtype === 'Contra') return 'badge bg-amber-50 text-amber-700 ring-amber-600/20'
  if (vtype === 'Receipt') return 'badge bg-emerald-50 text-emerald-700 ring-emerald-600/20'
  if (vtype === 'Payment') return 'badge bg-blue-50 text-blue-700 ring-blue-600/20'
  return 'badge badge-gray'
}

function modeBadge(mode: string) {
  const m = (mode || 'OTHER').toUpperCase()
  if (m === 'UPI') return 'badge bg-violet-50 text-violet-700 ring-violet-600/20'
  if (m === 'NEFT' || m === 'RTGS' || m === 'IMPS') return 'badge bg-sky-50 text-sky-700 ring-sky-600/20'
  if (m === 'ATM' || m === 'CASH') return 'badge bg-emerald-50 text-emerald-700 ring-emerald-600/20'
  if (m === 'CHARGES' || m === 'TAX') return 'badge bg-rose-50 text-rose-700 ring-rose-600/20'
  return 'badge badge-gray'
}

// Sentinel label used by the group picker to open the "create ledger" dialog.
const CREATE_NEW_LEDGER_LABEL = '+ Create new ledger & assign all…'

// Full set of Tally parent groups a ledger can be created under.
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

function rulePatternFor(groupName: string): string {
  return groupName.replace(/^(UPI|NEFT|IMPS|RTGS)\s+(Payment|Receipt)\s+(to|from)\s+/i, '').trim()
}

export default function Transactions() {
  const { activeCompany } = useAppStore()
  const queryClient = useQueryClient()
  const [viewMode, setViewMode] = useState<'LIST' | 'GROUPED'>('LIST')
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState<string>('ALL')
  const [voucherFilter, setVoucherFilter] = useState<string>('ALL')
  const [minAmount, setMinAmount] = useState('')
  const [maxAmount, setMaxAmount] = useState('')
  const [sortBy, setSortBy] = useState<'DATE_DESC' | 'DATE_ASC' | 'AMT_DESC' | 'AMT_ASC' | 'LEDGER_ASC'>('DATE_DESC')
  const [showRaw, setShowRaw] = useState(false)
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [bulkLedger, setBulkLedger] = useState('')
  const [rememberRule, setRememberRule] = useState(true)
  const [busy, setBusy] = useState(false)
  const [exportOpen, setExportOpen] = useState(false)
  const [createForGroup, setCreateForGroup] = useState<PartyGroup | null>(null)
  const [newLedgerName, setNewLedgerName] = useState('')
  const [newLedgerGroup, setNewLedgerGroup] = useState('Sundry Debtors')
  const [creating, setCreating] = useState(false)
  const [syncing, setSyncing] = useState(false)
  const [fileFilter, setFileFilter] = useState<string>('ALL')
  const [showBankNarration, setShowBankNarration] = useState(false)
  const [expandedGroups, setExpandedGroups] = useState<Set<string>>(new Set())
  // Only this many rows are mounted at once. Rendering every row of a large
  // company (thousands of transactions) is what made the page lag; more rows
  // load as the user scrolls and the "Show more" button appends another batch.
  const [listRenderCap, setListRenderCap] = useState(200)

  const { data: transactions = [], isLoading } = useQuery({
    queryKey: ['transactions', activeCompany?.id],
    queryFn: () => transactionsService.list(activeCompany ? { company_id: activeCompany.id } : undefined),
  })

  const { data: files = [] } = useQuery<UploadedFile[]>({
    queryKey: ['files', activeCompany?.id],
    queryFn: () => filesService.list(activeCompany?.id),
    enabled: !!activeCompany,
  })

  const { data: groups = [], isLoading: loadingGroups } = useQuery<PartyGroup[]>({
    queryKey: ['party-summary', activeCompany?.id, fileFilter],
    queryFn: () =>
      transactionsService.partySummary(activeCompany?.id, fileFilter === 'ALL' ? undefined : fileFilter),
    enabled: viewMode === 'GROUPED',
  })

  const { data: ledgers = [] } = useQuery<{ id: string; ledger_name: string; parent_group?: string | null }[]>({
    queryKey: ['ledgers', activeCompany?.id],
    queryFn: () =>
      api.get('/ledgers', { params: activeCompany ? { company_id: activeCompany.id } : undefined }).then((r) => r.data.data ?? []),
  })

  // De-duplicated ledger list — a ledger must never show twice even if the
  // synced list happens to contain duplicate rows.
  const uniqueLedgers = useMemo(() => {
    const seen = new Set<string>()
    return ledgers.filter((l) => {
      const key = l.ledger_name.trim().toLowerCase()
      if (seen.has(key)) return false
      seen.add(key)
      return true
    })
  }, [ledgers])

  // Shared options for the searchable row/bulk ledger pickers. Kept as one
  // stable array so hundreds of pickers don't each rebuild a 1000+ item list.
  const ledgerPickerOptions = useMemo(
    () => uniqueLedgers.map((l) => ({ name: l.ledger_name, group: l.parent_group ?? undefined })),
    [uniqueLedgers]
  )

  // Ledgers grouped as bank accounts — the only valid choices for a statement's
  // bank side. Used by the "Bank account for statement" panel below.
  const bankLedgerOptions = useMemo(
    () =>
      uniqueLedgers
        .filter((l) => (l.parent_group ?? '').toLowerCase().includes('bank'))
        .map((l) => ({ name: l.ledger_name, group: l.parent_group ?? undefined })),
    [uniqueLedgers]
  )

  // Every ledger plus the "create new" entry, for the per-group assign picker.
  const assignOptions = useMemo(
    () => [
      ...uniqueLedgers.map((l) => ({ name: l.ledger_name, group: l.parent_group ?? undefined })),
      { name: CREATE_NEW_LEDGER_LABEL },
    ],
    [uniqueLedgers]
  )

  // ----- Bank account for the selected statement -----------------------------
  const [bankFileId, setBankFileId] = useState('')
  const [bankLedgerValue, setBankLedgerValue] = useState('')
  const [bankAccountValue, setBankAccountValue] = useState('')
  const [savingBank, setSavingBank] = useState(false)

  // Keep the target file valid: fall back to the file filter, else the first file.
  useEffect(() => {
    if (viewMode !== 'GROUPED') return
    setBankFileId((prev) => {
      if (prev && files.some((f) => f.file_id === prev)) return prev
      if (fileFilter !== 'ALL') return fileFilter
      return files[0]?.file_id ?? ''
    })
  }, [viewMode, fileFilter, files])

  // Load the file's saved bank account whenever the target file changes.
  useEffect(() => {
    const f = files.find((x) => x.file_id === bankFileId)
    setBankLedgerValue(f?.bank_ledger ?? '')
    setBankAccountValue(f?.account_number ?? '')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bankFileId])

  // Auto-sync of ledgers for the active company is handled globally
  // (see useCompanyLedgerSync), so every sync/company-swap refreshes the
  // bank accounts and ledger options used here.

  const handleSaveBank = async () => {
    if (!bankFileId) return
    setSavingBank(true)
    try {
      await filesService.setBank(bankFileId, {
        bankLedger: bankLedgerValue.trim() || null,
        accountNumber: bankAccountValue.trim() || null,
      })
      toast.success('Bank account saved for this statement')
      queryClient.invalidateQueries({ queryKey: ['files'] })
      queryClient.invalidateQueries({ queryKey: ['transactions'] })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Could not save bank account')
    } finally {
      setSavingBank(false)
    }
  }

  const filtered = useMemo(() => {
    const min = minAmount.trim() ? Number(minAmount) : null
    const max = maxAmount.trim() ? Number(maxAmount) : null

    const rows = transactions.filter((t) => {
      if (fileFilter !== 'ALL' && t.file_id !== fileFilter) return false
      if (statusFilter !== 'ALL' && t.approval_status !== statusFilter) return false
      if (voucherFilter !== 'ALL' && (t.voucher_type || 'Payment') !== voucherFilter) return false
      const amt = Math.max(Number(t.debit_amount) || 0, Number(t.credit_amount) || 0)
      if (min !== null && amt < min) return false
      if (max !== null && amt > max) return false
      if (search.trim()) {
        const q = search.toLowerCase()
        return (
          (t.narration_cleaned ?? '').toLowerCase().includes(q) ||
          t.narration.toLowerCase().includes(q) ||
          (t.suggested_ledger ?? '').toLowerCase().includes(q) ||
          (t.approved_ledger ?? '').toLowerCase().includes(q) ||
          (t.voucher_type ?? '').toLowerCase().includes(q) ||
          (t.payment_mode ?? '').toLowerCase().includes(q) ||
          t.transaction_date.includes(q)
        )
      }
      return true
    })

    return rows.sort((a, b) => {
      const amtA = Math.max(Number(a.debit_amount) || 0, Number(a.credit_amount) || 0)
      const amtB = Math.max(Number(b.debit_amount) || 0, Number(b.credit_amount) || 0)
      if (sortBy === 'DATE_ASC') return a.transaction_date.localeCompare(b.transaction_date)
      if (sortBy === 'AMT_DESC') return amtB - amtA
      if (sortBy === 'AMT_ASC') return amtA - amtB
      if (sortBy === 'LEDGER_ASC') {
        return (a.approved_ledger || a.suggested_ledger || '').localeCompare(b.approved_ledger || b.suggested_ledger || '')
      }
      return b.transaction_date.localeCompare(a.transaction_date)
    })
  }, [transactions, search, statusFilter, voucherFilter, minAmount, maxAmount, sortBy, fileFilter])

  // Windowed rendering: only mount `listRenderCap` rows. Selection/bulk actions
  // still operate on the whole `filtered` set, so "select all" and bulk assign
  // are unaffected — only the number of DOM rows changes.
  const visibleTransactions = useMemo(
    () => (listRenderCap >= filtered.length ? filtered : filtered.slice(0, listRenderCap)),
    [filtered, listRenderCap]
  )
  const hasMoreTransactions = listRenderCap < filtered.length

  // Any change to the filters/sort/company starts a fresh window.
  useEffect(() => {
    setListRenderCap(200)
  }, [search, statusFilter, voucherFilter, minAmount, maxAmount, sortBy, fileFilter, activeCompany?.id])

  // Auto-load the next batch when the sentinel below the last row scrolls near.
  const loadMoreRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (viewMode !== 'LIST' || !hasMoreTransactions) return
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
  }, [viewMode, hasMoreTransactions, filtered.length])

  const counts = useMemo(() => {
    const c = { Payment: 0, Receipt: 0, Contra: 0 }
    transactions.forEach((t) => {
      if (t.voucher_type === 'Contra') c.Contra++
      else if (t.voucher_type === 'Receipt') c.Receipt++
      else c.Payment++
    })
    return c
  }, [transactions])

  // Fast lookup so an expanded party group can list its underlying entries.
  const txById = useMemo(() => {
    const m = new Map<string, Transaction>()
    transactions.forEach((t) => m.set(t.transaction_id, t))
    return m
  }, [transactions])

  const toggleGroup = (name: string) => {
    setExpandedGroups((prev) => {
      const next = new Set(prev)
      if (next.has(name)) next.delete(name)
      else next.add(name)
      return next
    })
  }

  const allSelected = filtered.length > 0 && filtered.every((t) => selected.has(t.transaction_id))

  const toggleAll = () => {
    if (allSelected) setSelected(new Set())
    else setSelected(new Set(filtered.map((t) => t.transaction_id)))
  }

  const toggleOne = (id: string) => {
    setSelected((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  // Light refresh for actions that only change transactions/vouchers. The full
  // ledger chart (which can be thousands of rows) and engine status are *not*
  // re-fetched here — engine status polls itself, and ledgers are only pulled
  // again when the action can actually add one.
  const refresh = ({ ledgers: withLedgers = false }: { ledgers?: boolean } = {}) => {
    queryClient.invalidateQueries({ queryKey: ['transactions'] })
    queryClient.invalidateQueries({ queryKey: ['party-summary'] })
    queryClient.invalidateQueries({ queryKey: ['mappings'] })
    queryClient.invalidateQueries({ queryKey: ['vouchers'] })
    queryClient.invalidateQueries({ queryKey: ['files'] })
    if (withLedgers) queryClient.invalidateQueries({ queryKey: ['ledgers'] })
  }

  const handleSyncLedgers = async () => {
    if (!activeCompany) {
      toast.error('Select a company first')
      return
    }
    setSyncing(true)
    try {
      const res = await api.post('/ledgers/sync', {
        company_id: activeCompany.id,
        tally_version: activeCompany.tally_version,
      })
      if (res.data.success === false) {
        toast.error(res.data.error?.message || 'Could not fetch ledgers from Tally')
        return
      }
      const data = res.data.data
      toast.success(
        `Synced ${data?.total ?? 0} ledger(s) from Tally${data?.created ? ` (${data.created} new)` : ''}`
      )
      refresh({ ledgers: true })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Ledger sync failed')
    } finally {
      setSyncing(false)
    }
  }

  const handleAutoClassify = async () => {
    setBusy(true)
    try {
      const res = await transactionsService.autoClassify(activeCompany?.id, false)
      toast.success(`Auto-classified ${res.updated} transaction(s) (${res.rules_applied} custom rules)`)
      refresh({ ledgers: true })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Auto-classify failed')
    } finally {
      setBusy(false)
    }
  }

  const handleOneClickPipeline = async () => {
    if (!activeCompany) {
      toast.error('Select a company first')
      return
    }
    setBusy(true)
    try {
      const ids = selected.size > 0 ? Array.from(selected) : undefined
      const res = await transactionsService.approveAndGenerate(activeCompany.id, ids)
      toast.success(
        `Approved ${res.approved_count} & generated ${res.generated_count} balanced Tally voucher(s)!`
      )
      setSelected(new Set())
      refresh()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Pipeline failed')
    } finally {
      setBusy(false)
    }
  }

  const handleExport = async (format: 'csv' | 'excel' | 'pdf' | 'json') => {
    setExportOpen(false)
    try {
      await transactionsService.exportFile(format, activeCompany?.id)
      toast.success(`Transactions exported to ${format === 'excel' ? 'Excel' : format.toUpperCase()}`)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Export failed')
    }
  }

  const handleStatus = async (tx: Transaction, status: 'APPROVED' | 'REJECTED') => {
    try {
      await transactionsService.update(tx.transaction_id, {
        approval_status: status,
        approved_ledger: tx.approved_ledger || tx.suggested_ledger || undefined,
      })
      toast.success(`Transaction ${status.toLowerCase()}`)
      refresh()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Update failed')
    }
  }

  const handleLedgerChange = async (tx: Transaction, ledgerName: string) => {
    try {
      await transactionsService.update(tx.transaction_id, { approved_ledger: ledgerName })
      toast.success('Ledger updated')
      refresh()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Update failed')
    }
  }

  const handleGroupAssign = async (group: PartyGroup, ledgerName: string) => {
    if (!ledgerName) return
    try {
      const res = await transactionsService.bulkAssignLedger(group.transaction_ids, ledgerName, {
        companyId: activeCompany?.id,
        rememberRule,
        rulePattern: rulePatternFor(group.group_name),
      })
      toast.success(
        `Assigned "${ledgerName}" to ${res.updated} entries${res.rule_created ? ' (rule saved!)' : ''}`
      )
      refresh()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Group assign failed')
    }
  }

  const openCreateLedger = (group: PartyGroup) => {
    setCreateForGroup(group)
    setNewLedgerName(group.group_name || '')
    setNewLedgerGroup(group.voucher_type === 'Receipt' ? 'Sundry Debtors' : 'Sundry Creditors')
  }

  const handleCreateLedgerAndAssign = async (e: React.FormEvent) => {
    e.preventDefault()
    const group = createForGroup
    const name = newLedgerName.trim()
    if (!activeCompany || !group) return
    if (!name) {
      toast.error('Ledger name is required')
      return
    }
    if (ledgers.some((l) => l.ledger_name.toLowerCase() === name.toLowerCase())) {
      toast.error(`A ledger named "${name}" already exists. Pick it from the list instead.`)
      return
    }
    setCreating(true)
    try {
      await api.post('/ledgers', {
        company_id: activeCompany.id,
        ledger_name: name,
        parent_group: newLedgerGroup,
      })
      const res = await transactionsService.bulkAssignLedger(group.transaction_ids, name, {
        companyId: activeCompany.id,
        rememberRule,
        rulePattern: rulePatternFor(group.group_name),
      })
      toast.success(
        `Created "${name}" (${newLedgerGroup}) and assigned it to ${res.updated} entries${res.rule_created ? ' (rule saved!)' : ''}`
      )
      setCreateForGroup(null)
      setNewLedgerName('')
      refresh({ ledgers: true })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to create ledger')
    } finally {
      setCreating(false)
    }
  }

  const handleBulkAssign = async () => {
    if (!bulkLedger || selected.size === 0) return
    setBusy(true)
    try {
      await transactionsService.bulkAssignLedger(Array.from(selected), bulkLedger)
      toast.success(`Assigned "${bulkLedger}" to ${selected.size} transaction(s)`)
      setBulkLedger('')
      refresh()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Bulk assign failed')
    } finally {
      setBusy(false)
    }
  }

  const handleDelete = async (id: string) => {
    try {
      await transactionsService.remove(id)
      selected.delete(id)
      setSelected(new Set(selected))
      toast.success('Transaction deleted')
      refresh()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Delete failed')
    }
  }

  const handleBulk = async (action: 'APPROVE' | 'REJECT') => {
    if (selected.size === 0) return
    setBusy(true)
    try {
      await transactionsService.bulkReview(Array.from(selected), action)
      toast.success(`${selected.size} transaction(s) ${action === 'APPROVE' ? 'approved' : 'rejected'}`)
      setSelected(new Set())
      refresh()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Bulk action failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Workspace"
        title="Transactions"
        description={`${filtered.length} of ${transactions.length} shown · Contra ${counts.Contra} · Payment ${counts.Payment} · Receipt ${counts.Receipt} auto-detected`}
        icon={List}
        actions={
          <>
            <button onClick={handleAutoClassify} disabled={busy || transactions.length === 0} className="btn-secondary">
              <Sparkles className="h-4 w-4 text-brand-600" />
              Auto-Classify
            </button>
            <div className="relative">
              <button
                onClick={() => setExportOpen((v) => !v)}
                disabled={transactions.length === 0}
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
            <button onClick={handleOneClickPipeline} disabled={busy || transactions.length === 0} className="btn-primary">
              <Zap className="h-4 w-4" />
              {selected.size > 0 ? `Approve & Generate (${selected.size})` : '1-Click Approve & Generate'}
            </button>
          </>
        }
      />

      {/* View Switcher + Filters */}
      <div className="card space-y-4 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex rounded-xl border border-slate-200 bg-slate-50 p-1">
            <button
              onClick={() => setViewMode('LIST')}
              className={clsx(
                'inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors',
                viewMode === 'LIST' ? 'bg-white text-slate-900 shadow-xs ring-1 ring-inset ring-slate-200' : 'text-slate-600 hover:text-slate-900'
              )}
            >
              <List className="h-3.5 w-3.5" />
              All Transactions
            </button>
            <button
              onClick={() => setViewMode('GROUPED')}
              className={clsx(
                'inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors',
                viewMode === 'GROUPED' ? 'bg-white text-slate-900 shadow-xs ring-1 ring-inset ring-slate-200' : 'text-slate-600 hover:text-slate-900'
              )}
            >
              <Layers className="h-3.5 w-3.5" />
              Group by Party / Bulk Clear
            </button>
          </div>

          {viewMode === 'LIST' && (
            <button
              onClick={() => setShowRaw((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs font-semibold text-slate-600 transition-colors hover:text-brand-600"
            >
              {showRaw ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
              {showRaw ? 'Hide raw narration' : 'Show raw bank narration'}
            </button>
          )}

          {viewMode === 'GROUPED' && (
            <div className="flex flex-wrap items-center gap-3">
              <button
                onClick={handleSyncLedgers}
                disabled={syncing || !activeCompany}
                className="btn-secondary btn-sm"
                title="Fetch every ledger from the open Tally company and list them for assignment"
              >
                {syncing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
                Sync ledgers from Tally
              </button>
              <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-700">
                <input
                  type="checkbox"
                  checked={rememberRule}
                  onChange={(e) => setRememberRule(e.target.checked)}
                  className="rounded border-slate-300"
                />
                Remember assignment as permanent rule
              </label>
              <button
                onClick={() => setShowBankNarration((v) => !v)}
                className="btn-secondary btn-sm"
                aria-pressed={showBankNarration}
                title="Show the raw bank narration for each party group"
              >
                {showBankNarration ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                {showBankNarration ? 'Hide bank narration' : 'Show bank narration'}
              </button>
            </div>
          )}
        </div>

        {/* Uploaded-file filter — view transactions from a single uploaded file */}
        {files.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="file-filter" className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600">
              <FileText className="h-3.5 w-3.5 text-slate-400" />
              Uploaded file
            </label>
            <select
              id="file-filter"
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

        {viewMode === 'LIST' && (
          <div className="grid grid-cols-1 gap-2 md:grid-cols-2 lg:grid-cols-6">
            <div className="relative lg:col-span-2">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                type="text"
                placeholder="Search narration, ledger, mode…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="input pl-9"
              />
            </div>
            <select
              value={voucherFilter}
              onChange={(e) => setVoucherFilter(e.target.value)}
              className="input"
              aria-label="Voucher type"
            >
              <option value="ALL">All Voucher Types</option>
              <option value="Payment">Payment ({counts.Payment})</option>
              <option value="Receipt">Receipt ({counts.Receipt})</option>
              <option value="Contra">Contra ({counts.Contra})</option>
            </select>
            <input
              type="number"
              placeholder="Min ₹"
              value={minAmount}
              onChange={(e) => setMinAmount(e.target.value)}
              className="input"
              aria-label="Minimum amount"
            />
            <input
              type="number"
              placeholder="Max ₹"
              value={maxAmount}
              onChange={(e) => setMaxAmount(e.target.value)}
              className="input"
              aria-label="Maximum amount"
            />
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
              className="input"
              aria-label="Sort by"
            >
              <option value="DATE_DESC">Date: Newest</option>
              <option value="DATE_ASC">Date: Oldest</option>
              <option value="AMT_DESC">Amount: High → Low</option>
              <option value="AMT_ASC">Amount: Low → High</option>
              <option value="LEDGER_ASC">Ledger: A → Z</option>
            </select>
          </div>
        )}

        {viewMode === 'LIST' && (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="inline-flex rounded-xl border border-slate-200 bg-slate-50 p-1">
              {['ALL', 'PENDING', 'APPROVED', 'REJECTED'].map((s) => (
                <button
                  key={s}
                  onClick={() => setStatusFilter(s)}
                  className={clsx(
                    'rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors',
                    statusFilter === s ? 'bg-white text-slate-900 shadow-xs ring-1 ring-inset ring-slate-200' : 'text-slate-600 hover:text-slate-900'
                  )}
                >
                  {s}
                </button>
              ))}
            </div>

            {selected.size > 0 && (
              <div className="flex flex-wrap items-center gap-2 rounded-xl border border-brand-200 bg-brand-50/60 px-3 py-2">
                <span className="text-xs font-bold text-brand-700">{selected.size} selected</span>
                <button onClick={() => handleBulk('APPROVE')} disabled={busy} className="btn-secondary btn-sm">
                  <Check className="h-3.5 w-3.5 text-emerald-600" /> Approve
                </button>
                <button onClick={() => handleBulk('REJECT')} disabled={busy} className="btn-secondary btn-sm">
                  <X className="h-3.5 w-3.5 text-rose-600" /> Reject
                </button>
                <LedgerPicker
                  value={bulkLedger}
                  onChange={setBulkLedger}
                  options={ledgerPickerOptions}
                  emptyLabel="Assign ledger…"
                  ariaLabel="Assign ledger to selected"
                  className="w-56"
                />
                <button onClick={handleBulkAssign} disabled={busy || !bulkLedger} className="btn-primary btn-sm">
                  <FilePlus2 className="h-3.5 w-3.5" /> Apply
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      {/* GROUPED VIEW (FastInflow Bulk Suspense Clearing) */}
      {viewMode === 'GROUPED' && (
        <div className="space-y-4">
          {/* Bank account for the statement — overrides auto-detection. */}
          {files.length > 0 && (
            <div className="card p-4">
              <div className="mb-3 flex items-start gap-2">
                <Info className="mt-0.5 h-4 w-4 shrink-0 text-brand-500" />
                <div>
                  <p className="text-sm font-semibold text-slate-800">Bank account for this statement</p>
                  <p className="text-xs text-slate-500">
                    Select the Tally bank ledger this statement belongs to. It overrides auto-detection and is used for every voucher generated from this file.
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap items-end gap-3">
                <div className="min-w-[14rem] flex-1">
                  <label className="label mb-1 block">Statement</label>
                  <select
                    value={bankFileId}
                    onChange={(e) => setBankFileId(e.target.value)}
                    className="input"
                    aria-label="Select statement"
                  >
                    {files.map((f) => (
                      <option key={f.file_id} value={f.file_id}>
                        {f.filename} — {f.transaction_count} txn{f.transaction_count === 1 ? '' : 's'}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="min-w-[16rem] flex-1">
                  <label className="label mb-1 block">Bank ledger (from Tally)</label>
                  <LedgerPicker
                    value={bankLedgerValue}
                    options={bankLedgerOptions}
                    onChange={setBankLedgerValue}
                    ariaLabel="Bank ledger"
                    emptyLabel="Search bank ledger…"
                    placeholder="Search bank ledger…"
                    allowCustom
                  />
                </div>
                <div className="w-44">
                  <label className="label mb-1 block">Account number</label>
                  <input
                    type="text"
                    value={bankAccountValue}
                    onChange={(e) => setBankAccountValue(e.target.value)}
                    placeholder="e.g. 1234567890"
                    className="input"
                    aria-label="Account number"
                  />
                </div>
                <button
                  onClick={handleSaveBank}
                  disabled={savingBank || !bankFileId}
                  className="btn-primary btn-sm"
                >
                  {savingBank ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Check className="h-3.5 w-3.5" />}
                  Save
                </button>
              </div>
            </div>
          )}

        <div className="card-flush">
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  {['Party / Simple Narration', 'Entries', 'Voucher Type', 'Total Debit', 'Total Credit', 'Assigned Ledger (Apply to All)'].map((h) => (
                    <th key={h}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {loadingGroups && (
                  <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-400">Grouping transactions…</td></tr>
                )}
                {!loadingGroups && groups.length === 0 && (
                  <tr>
                    <td colSpan={6}>
                      <EmptyState icon={Layers} title="No groups to clear" description="Extract transactions first, then group them here by party." />
                    </td>
                  </tr>
                )}
                {!loadingGroups && groups.map((g) => {
                  const expanded = expandedGroups.has(g.group_name)
                  const groupTxns = g.transaction_ids
                    .map((id) => txById.get(id))
                    .filter((t): t is Transaction => !!t)
                  return (
                    <Fragment key={g.group_name}>
                      <tr>
                        <td className="font-medium text-slate-800">
                          <button
                            type="button"
                            onClick={() => toggleGroup(g.group_name)}
                            className="flex items-center gap-2 text-left"
                            aria-expanded={expanded}
                            aria-label={`${expanded ? 'Hide' : 'Show'} entries in ${g.group_name}`}
                          >
                            <ChevronDown
                              className={clsx(
                                'h-4 w-4 shrink-0 text-slate-400 transition-transform',
                                !expanded && '-rotate-90'
                              )}
                            />
                            {g.group_name}
                          </button>
                          {showBankNarration && groupTxns[0] && (
                            <p
                              className="mt-0.5 pl-6 font-mono text-[11px] text-slate-400"
                              title={groupTxns.map((t) => t.narration).join('\n')}
                            >
                              {groupTxns[0].narration}
                              {groupTxns.length > 1 && `  +${groupTxns.length - 1} more`}
                            </p>
                          )}
                        </td>
                        <td>
                          <span className="badge badge-blue">{g.count} txns</span>
                        </td>
                        <td>
                          <span className={voucherBadge(g.voucher_type)}>{g.voucher_type}</span>
                        </td>
                        <td className="whitespace-nowrap text-right font-semibold tabular-nums text-rose-600">
                          {g.total_debit !== '0.00' ? `₹${Number(g.total_debit).toLocaleString('en-IN', { minimumFractionDigits: 2 })}` : '—'}
                        </td>
                        <td className="whitespace-nowrap text-right font-semibold tabular-nums text-emerald-600">
                          {g.total_credit !== '0.00' ? `₹${Number(g.total_credit).toLocaleString('en-IN', { minimumFractionDigits: 2 })}` : '—'}
                        </td>
                        <td>
                          <LedgerPicker
                            value={g.suggested_ledger}
                            options={assignOptions}
                            onChange={(name) => {
                              if (name === CREATE_NEW_LEDGER_LABEL) openCreateLedger(g)
                              else handleGroupAssign(g, name)
                            }}
                            ariaLabel="Assign ledger to all entries in this group"
                            emptyLabel={g.suggested_ledger || 'Search ledger…'}
                            placeholder="Search ledger…"
                            className="min-w-[13rem]"
                          />
                        </td>
                      </tr>
                      {expanded && (
                        <tr>
                          <td colSpan={6} className="bg-slate-50/70 px-4 py-3">
                            {groupTxns.length === 0 ? (
                              <p className="text-xs text-slate-400">No entry details available for this group.</p>
                            ) : (
                              <table className="w-full text-xs">
                                <thead>
                                  <tr className="text-left text-slate-400">
                                    <th className="py-1 pr-4 font-medium">Date</th>
                                    <th className="py-1 pr-4 font-medium">Narration</th>
                                    {showBankNarration && <th className="py-1 pr-4 font-medium">Bank narration</th>}
                                    <th className="py-1 pr-4 text-right font-medium">Debit</th>
                                    <th className="py-1 pr-4 text-right font-medium">Credit</th>
                                    <th className="py-1 font-medium">Current ledger</th>
                                  </tr>
                                </thead>
                                <tbody>
                                  {groupTxns.map((t) => (
                                    <tr key={t.transaction_id} className="border-t border-slate-200/70">
                                      <td className="whitespace-nowrap py-1.5 pr-4 text-slate-600">{t.transaction_date}</td>
                                      <td className="py-1.5 pr-4 text-slate-700">{t.narration_cleaned || t.narration}</td>
                                      {showBankNarration && (
                                        <td className="py-1.5 pr-4 font-mono text-[11px] text-slate-500">{t.narration}</td>
                                      )}
                                      <td className="whitespace-nowrap py-1.5 pr-4 text-right tabular-nums text-rose-600">
                                        {Number(t.debit_amount) ? `₹${Number(t.debit_amount).toLocaleString('en-IN', { minimumFractionDigits: 2 })}` : '—'}
                                      </td>
                                      <td className="whitespace-nowrap py-1.5 pr-4 text-right tabular-nums text-emerald-600">
                                        {Number(t.credit_amount) ? `₹${Number(t.credit_amount).toLocaleString('en-IN', { minimumFractionDigits: 2 })}` : '—'}
                                      </td>
                                      <td className="py-1.5 text-slate-600">{t.approved_ledger || t.suggested_ledger || '—'}</td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            )}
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
      )}

      {/* LIST VIEW */}
      {viewMode === 'LIST' && (
        <div className="card-flush">
          <div className="overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th className="w-10">
                    <input type="checkbox" checked={allSelected} onChange={toggleAll} className="rounded border-slate-300" aria-label="Select all" />
                  </th>
                  {['Date', 'Type', 'Mode', 'Narration', 'Debit', 'Credit', 'Ledger', 'Bank / Account', 'Status', 'Actions'].map((h) => (
                    <th key={h}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {isLoading && (
                  <tr><td colSpan={11} className="px-4 py-8 text-center text-slate-400">Loading…</td></tr>
                )}
                {!isLoading && filtered.length === 0 && (
                  <tr>
                    <td colSpan={11}>
                      <EmptyState icon={List} title="No transactions match your filters" description="Try clearing the search or widening the amount range." />
                    </td>
                  </tr>
                )}
                {visibleTransactions.map((t) => {
                  const currentLedger = t.approved_ledger || t.suggested_ledger || ''
                  const simpleText = t.narration_cleaned || t.narration
                  return (
                    <tr key={t.transaction_id}>
                      <td>
                        <input
                          type="checkbox"
                          checked={selected.has(t.transaction_id)}
                          onChange={() => toggleOne(t.transaction_id)}
                          className="rounded border-slate-300"
                          aria-label="Select transaction"
                        />
                      </td>
                      <td className="whitespace-nowrap text-slate-700">{t.transaction_date}</td>
                      <td className="whitespace-nowrap">
                        <span className={voucherBadge(t.voucher_type)}>{t.voucher_type}</span>
                      </td>
                      <td className="whitespace-nowrap">
                        <span className={modeBadge(t.payment_mode)}>{t.payment_mode || 'OTHER'}</span>
                      </td>
                      <td className="max-w-sm" title={t.narration}>
                        <p className="truncate font-medium text-slate-800">{simpleText}</p>
                        {showRaw && t.narration !== simpleText && (
                          <p className="mt-0.5 truncate font-mono text-[11px] text-slate-400">{t.narration}</p>
                        )}
                      </td>
                      <td className="whitespace-nowrap text-right font-semibold tabular-nums text-rose-600">
                        {t.debit_amount !== '0.00' ? `₹${Number(t.debit_amount).toLocaleString('en-IN', { minimumFractionDigits: 2 })}` : '—'}
                      </td>
                      <td className="whitespace-nowrap text-right font-semibold tabular-nums text-emerald-600">
                        {t.credit_amount !== '0.00' ? `₹${Number(t.credit_amount).toLocaleString('en-IN', { minimumFractionDigits: 2 })}` : '—'}
                      </td>
                      <td>
                        <LedgerPicker
                          value={currentLedger}
                          onChange={(name) => handleLedgerChange(t, name)}
                          options={ledgerPickerOptions}
                          emptyLabel="Select ledger…"
                          ariaLabel="Assigned ledger"
                          className="min-w-[12rem]"
                        />
                      </td>
                      <td className="text-slate-600">
                        {t.bank_ledger || t.bank_name || t.account_number ? (
                          <div>
                            <div className="font-medium text-slate-800">{t.bank_ledger || t.bank_name || '—'}</div>
                            {t.account_number && !(t.bank_ledger || '').includes(t.account_number) && (
                              <div className="text-xs text-slate-400">A/c {t.account_number}</div>
                            )}
                          </div>
                        ) : (
                          <span className="text-slate-300">—</span>
                        )}
                      </td>
                      <td>
                        <span className={statusBadge(t.approval_status)}>
                          <span className="badge-dot" aria-hidden />
                          {t.approval_status}
                        </span>
                      </td>
                      <td className="whitespace-nowrap">
                        <div className="flex items-center gap-1">
                          {t.approval_status !== 'APPROVED' && (
                            <button
                              onClick={() => handleStatus(t, 'APPROVED')}
                              className="grid h-8 w-8 place-items-center rounded-lg text-emerald-600 transition-colors hover:bg-emerald-50"
                              title="Approve"
                              aria-label="Approve transaction"
                            >
                              <Check className="h-4 w-4" />
                            </button>
                          )}
                          {t.approval_status !== 'REJECTED' && (
                            <button
                              onClick={() => handleStatus(t, 'REJECTED')}
                              className="grid h-8 w-8 place-items-center rounded-lg text-amber-600 transition-colors hover:bg-amber-50"
                              title="Reject"
                              aria-label="Reject transaction"
                            >
                              <X className="h-4 w-4" />
                            </button>
                          )}
                          <button
                            onClick={() => handleDelete(t.transaction_id)}
                            className="grid h-8 w-8 place-items-center rounded-lg text-slate-400 transition-colors hover:bg-rose-50 hover:text-rose-600"
                            title="Delete"
                            aria-label="Delete transaction"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
                {hasMoreTransactions && (
                  <tr>
                    <td colSpan={11} className="px-4 py-4 text-center">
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
      )}

      {/* CREATE LEDGER & ASSIGN ALL MODAL */}
      {createForGroup && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div
            className="absolute inset-0 bg-slate-950/50 backdrop-blur-sm"
            onClick={() => { if (!creating) setCreateForGroup(null) }}
          />
          <div className="relative z-10 w-full max-w-lg rounded-2xl border border-slate-200 bg-white shadow-pop">
            <div className="flex items-start justify-between gap-4 border-b border-slate-100 px-5 py-4">
              <div>
                <h2 className="section-title">Create a new ledger &amp; assign all</h2>
                <p className="section-subtitle mt-0.5">
                  Applies to all {createForGroup.count} {createForGroup.count === 1 ? 'entry' : 'entries'} in "{createForGroup.group_name}".
                </p>
              </div>
              <button
                type="button"
                onClick={() => setCreateForGroup(null)}
                disabled={creating}
                className="grid h-8 w-8 shrink-0 place-items-center rounded-lg text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 disabled:opacity-50"
                aria-label="Close"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <form onSubmit={handleCreateLedgerAndAssign} className="space-y-4 px-5 py-4">
              <div>
                <label htmlFor="new-ledger-name" className="label">Ledger name</label>
                <input
                  id="new-ledger-name"
                  type="text"
                  value={newLedgerName}
                  onChange={(e) => setNewLedgerName(e.target.value)}
                  placeholder="e.g. Amazon Seller"
                  className="input"
                  autoFocus
                  required
                />
              </div>
              <div>
                <label htmlFor="new-ledger-group" className="label">Parent group (under)</label>
                <select
                  id="new-ledger-group"
                  value={newLedgerGroup}
                  onChange={(e) => setNewLedgerGroup(e.target.value)}
                  className="input"
                >
                  {PARENT_GROUPS.map((g) => (
                    <option key={g} value={g}>{g}</option>
                  ))}
                </select>
              </div>
              <div className="flex items-start gap-2 rounded-xl bg-brand-50/60 px-3 py-2.5 text-xs text-brand-700">
                <Info className="mt-0.5 h-3.5 w-3.5 flex-shrink-0" />
                <span>A Tally ledger needs both a name and a parent group. The new ledger is created first, then applied to every entry in this group.</span>
              </div>
              <div className="flex justify-end gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => setCreateForGroup(null)}
                  disabled={creating}
                  className="btn-secondary"
                >
                  Cancel
                </button>
                <button type="submit" disabled={creating} className="btn-primary">
                  {creating ? <Loader2 className="h-4 w-4 animate-spin" /> : <FilePlus2 className="h-4 w-4" />}
                  Create &amp; Assign All
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
