import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Building2, Plus, Trash2, Database, PlugZap } from 'lucide-react'
import toast from 'react-hot-toast'
import { clsx } from 'clsx'
import { api } from '../../services/api'
import { companiesService } from '../../services/companies'
import { useAppStore } from '../../store/appStore'
import type { TallyVersion } from '../../types'

export default function Settings() {
  const queryClient = useQueryClient()
  const { activeCompany, setActiveCompany } = useAppStore()

  const [newCompanyName, setNewCompanyName] = useState('')
  const [newTallyVersion, setNewTallyVersion] = useState<TallyVersion>('PRIME')

  const [tallyHost, setTallyHost] = useState('127.0.0.1')
  const [tallyPort, setTallyPort] = useState('9000')
  const [tallyInfo, setTallyInfo] = useState<string | null>(null)

  const { data: companies = [] } = useQuery({
    queryKey: ['companies'],
    queryFn: companiesService.list,
  })

  const createCompanyMutation = useMutation({
    mutationFn: () => companiesService.create({ name: newCompanyName.trim(), tally_version: newTallyVersion }),
    onSuccess: (created) => {
      setNewCompanyName('')
      setActiveCompany(created)
      queryClient.invalidateQueries({ queryKey: ['companies'] })
      toast.success(`Company "${created.name}" created`)
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Failed to create company'),
  })

  const deleteCompanyMutation = useMutation({
    mutationFn: (id: string) => companiesService.remove(id),
    onSuccess: (_, id) => {
      if (activeCompany?.id === id) setActiveCompany(null)
      queryClient.invalidateQueries({ queryKey: ['companies'] })
      toast.success('Company deleted')
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Delete failed'),
  })

  const connectMutation = useMutation({
    mutationFn: () => api.post('/tally/connect', { host: tallyHost, port: Number(tallyPort) }),
    onSuccess: async (res) => {
      const data = res.data?.data ?? {}
      const imported: string[] = data.imported ?? []
      const label = `Connected to Tally at ${tallyHost}:${tallyPort}`

      await queryClient.invalidateQueries({ queryKey: ['companies'] })

      if (imported.length > 0) {
        const list = await companiesService.list()
        const match = list.find((c) => imported.includes(c.name))
        if (!activeCompany && (match || list[0])) setActiveCompany(match ?? list[0])
        setTallyInfo(`${label} · Imported ${imported.length} company(ies) from Tally: ${imported.join(', ')}`)
        toast.success(`Connected! Imported ${imported.length} company(ies) from Tally.`)
      } else {
        setTallyInfo(label)
        toast.success('Connected to Tally!')
      }
    },
    onError: () => {
      setTallyInfo(null)
      toast.error('Could not connect to Tally. Make sure TallyPrime/ERP 9 is running locally with XML port enabled.')
    },
  })

  const backupMutation = useMutation({
    mutationFn: () => api.post('/backup'),
    onSuccess: (res) => {
      const path = res.data?.data?.backup_path
      toast.success(`Database backup created${path ? `: ${path}` : ''}`)
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Backup failed'),
  })

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Settings</h1>
        <p className="text-sm text-slate-500">Manage companies, Tally connection settings, and local database backups.</p>
      </div>

      {/* Company Management */}
      <div className="card space-y-4">
        <div className="flex items-center gap-2">
          <Building2 className="h-5 w-5 text-brand-600" />
          <h2 className="text-base font-semibold text-slate-900">Companies</h2>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (newCompanyName.trim()) createCompanyMutation.mutate()
          }}
          className="grid grid-cols-1 gap-3 sm:grid-cols-3"
        >
          <input
            type="text"
            placeholder="Company name"
            value={newCompanyName}
            onChange={(e) => setNewCompanyName(e.target.value)}
            className="input"
            required
          />
          <select
            value={newTallyVersion}
            onChange={(e) => setNewTallyVersion(e.target.value as TallyVersion)}
            className="input"
          >
            <option value="PRIME">TallyPrime</option>
            <option value="ERP9">Tally.ERP 9</option>
          </select>
          <button type="submit" disabled={createCompanyMutation.isPending} className="btn-primary">
            <Plus className="h-4 w-4" />
            Add Company
          </button>
        </form>

        <div className="divide-y divide-slate-100 rounded-lg border border-slate-200">
          {companies.map((c) => {
            const isActive = activeCompany?.id === c.id
            return (
              <div key={c.id} className="flex items-center justify-between px-4 py-3">
                <div>
                  <p className="text-sm font-medium text-slate-900">
                    {c.name}
                    {isActive && <span className="ml-2 badge badge-blue">Active</span>}
                  </p>
                  <p className="text-xs text-slate-500">{c.tally_version === 'PRIME' ? 'TallyPrime XML' : 'Tally.ERP 9 XML'}</p>
                </div>
                <div className="flex items-center gap-2">
                  {!isActive && (
                    <button onClick={() => setActiveCompany(c)} className="btn-secondary px-3 py-1.5 text-xs">
                      Switch
                    </button>
                  )}
                  <button
                    onClick={() => deleteCompanyMutation.mutate(c.id)}
                    className="rounded p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600"
                    title="Delete company"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            )
          })}
          {companies.length === 0 && (
            <p className="px-4 py-6 text-center text-sm text-slate-400">No companies configured yet.</p>
          )}
        </div>
      </div>

      {/* Tally Connection */}
      <div className="card space-y-4">
        <div className="flex items-center gap-2">
          <PlugZap className="h-5 w-5 text-brand-600" />
          <h2 className="text-base font-semibold text-slate-900">Tally Connection</h2>
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">Host</label>
            <input className="input" value={tallyHost} onChange={(e) => setTallyHost(e.target.value)} />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">Port</label>
            <input className="input" value={tallyPort} onChange={(e) => setTallyPort(e.target.value)} />
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <button
            onClick={() => connectMutation.mutate()}
            disabled={connectMutation.isPending}
            className="btn-primary"
          >
            {connectMutation.isPending ? 'Testing…' : 'Test Connection'}
          </button>
          {tallyInfo && <span className={clsx('text-sm font-medium text-emerald-600')}>{tallyInfo}</span>}
        </div>
      </div>

      {/* Backup & API info */}
      <div className="card space-y-4">
        <div className="flex items-center gap-2">
          <Database className="h-5 w-5 text-brand-600" />
          <h2 className="text-base font-semibold text-slate-900">Database &amp; API</h2>
        </div>
        <p className="text-sm text-slate-500">
          FastAPI backend running with SQLite persistence. Interactive API docs are available at{' '}
          <a href="/docs" target="_blank" rel="noreferrer" className="font-medium text-brand-600 hover:underline">
            /docs
          </a>{' '}
          (or <code>http://127.0.0.1:8765/docs</code>).
        </p>
        <button
          onClick={() => backupMutation.mutate()}
          disabled={backupMutation.isPending}
          className="btn-secondary"
        >
          {backupMutation.isPending ? 'Creating backup…' : 'Create Database Backup'}
        </button>
      </div>
    </div>
  )
}
