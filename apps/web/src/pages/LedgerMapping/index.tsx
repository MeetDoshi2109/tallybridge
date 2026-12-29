import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Trash2, Sparkles } from 'lucide-react'
import toast from 'react-hot-toast'
import { api } from '../../services/api'
import { transactionsService } from '../../services/transactions'
import { useAppStore } from '../../store/appStore'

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

export default function LedgerMapping() {
  const { activeCompany } = useAppStore()
  const queryClient = useQueryClient()

  const [ledgerName, setLedgerName] = useState('')
  const [parentGroup, setParentGroup] = useState('Indirect Expenses')

  const [pattern, setPattern] = useState('')
  const [selectedLedgerId, setSelectedLedgerId] = useState('')
  const [confidence, setConfidence] = useState(100)

  const { data: ledgers = [], isLoading: loadingLedgers } = useQuery<Ledger[]>({
    queryKey: ['ledgers', activeCompany?.id],
    queryFn: () =>
      api.get('/ledgers', { params: activeCompany ? { company_id: activeCompany.id } : undefined }).then((r) => r.data.data ?? []),
  })

  const { data: mappings = [], isLoading: loadingMappings } = useQuery<MappingRule[]>({
    queryKey: ['mappings', activeCompany?.id],
    queryFn: () =>
      api.get('/mappings', { params: activeCompany ? { company_id: activeCompany.id } : undefined }).then((r) => r.data.data ?? []),
  })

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

  const handleDeleteLedger = async (id: string) => {
    try {
      await api.delete(`/ledgers/${id}`)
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
      setConfidence(100)
      toast.success('Mapping rule added')
      queryClient.invalidateQueries({ queryKey: ['mappings'] })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to add rule')
    }
  }

  const handleDeleteRule = async (id: string) => {
    try {
      await api.delete(`/mappings/${id}`)
      toast.success('Rule removed')
      queryClient.invalidateQueries({ queryKey: ['mappings'] })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to remove rule')
    }
  }

  const handleApplyRules = async () => {
    if (!activeCompany) return
    try {
      const res = await transactionsService.autoClassify(activeCompany.id, false)
      toast.success(`Applied rules to ${res.updated} transaction(s)`)
      queryClient.invalidateQueries({ queryKey: ['transactions'] })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to apply rules')
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Ledgers &amp; Mapping Rules</h1>
          <p className="text-sm text-slate-500">Manage Tally ledgers and auto-classification rules for bank narrations.</p>
        </div>
        <button onClick={handleApplyRules} disabled={!activeCompany} className="btn-secondary">
          <Sparkles className="h-4 w-4 text-brand-600" />
          Apply Rules to Transactions
        </button>
      </div>

      {/* Add Mapping Rule */}
      <div className="card space-y-4">
        <h2 className="text-base font-semibold text-slate-900">Add Narration Mapping Rule</h2>
        <form onSubmit={handleAddRule} className="grid grid-cols-1 gap-3 md:grid-cols-4">
          <input
            type="text"
            placeholder="Keyword / Pattern (e.g. SWIGGY)"
            value={pattern}
            onChange={(e) => setPattern(e.target.value)}
            className="input"
            required
          />
          <select
            value={selectedLedgerId}
            onChange={(e) => setSelectedLedgerId(e.target.value)}
            className="input"
            required
          >
            <option value="">Select mapped ledger…</option>
            {ledgers.map((l) => (
              <option key={l.id} value={l.id}>{l.ledger_name}</option>
            ))}
          </select>
          <input
            type="number"
            min={1}
            max={100}
            value={confidence}
            onChange={(e) => setConfidence(Number(e.target.value))}
            className="input"
            placeholder="Confidence %"
          />
          <button type="submit" disabled={!activeCompany} className="btn-primary">
            <Plus className="h-4 w-4" />
            Add Rule
          </button>
        </form>
      </div>

      {/* Mapping Rules table */}
      <div className="card overflow-hidden p-0">
        <div className="border-b border-slate-200 px-6 py-4">
          <h2 className="text-base font-semibold text-slate-900">Active Mapping Rules</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr>
                {['Narration Pattern', 'Mapped Ledger', 'Confidence', 'Actions'].map((h) => (
                  <th key={h} className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wide text-slate-500">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loadingMappings && <tr><td colSpan={4} className="px-4 py-8 text-center text-slate-400">Loading…</td></tr>}
              {!loadingMappings && mappings.length === 0 && (
                <tr><td colSpan={4} className="px-4 py-8 text-center text-slate-400">No custom mapping rules yet. Add one above to automate classification.</td></tr>
              )}
              {mappings.map((rule) => (
                <tr key={rule.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-mono text-xs font-medium text-slate-800">{rule.narration_pattern}</td>
                  <td className="px-4 py-3 text-slate-700">{rule.ledger_name}</td>
                  <td className="px-4 py-3 text-slate-500">{rule.confidence}%</td>
                  <td className="px-4 py-3">
                    <button
                      onClick={() => handleDeleteRule(rule.id)}
                      className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Add Ledger + List */}
      <div className="card space-y-4">
        <h2 className="text-base font-semibold text-slate-900">Tally Ledgers ({ledgers.length})</h2>
        <form onSubmit={handleAddLedger} className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <input
            type="text"
            placeholder="New ledger name"
            value={ledgerName}
            onChange={(e) => setLedgerName(e.target.value)}
            className="input"
            required
          />
          <select value={parentGroup} onChange={(e) => setParentGroup(e.target.value)} className="input">
            {PARENT_GROUPS.map((g) => (
              <option key={g} value={g}>{g}</option>
            ))}
          </select>
          <button type="submit" disabled={!activeCompany} className="btn-secondary">
            <Plus className="h-4 w-4" />
            Add Ledger
          </button>
        </form>

        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {loadingLedgers && <p className="text-sm text-slate-400">Loading…</p>}
          {ledgers.map((l) => (
            <div key={l.id} className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2.5">
              <div>
                <p className="text-sm font-medium text-slate-800">{l.ledger_name}</p>
                <p className="text-xs text-slate-400">{l.parent_group}</p>
              </div>
              <button
                onClick={() => handleDeleteLedger(l.id)}
                className="rounded p-1 text-slate-300 hover:bg-red-50 hover:text-red-500"
                title="Delete ledger"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
