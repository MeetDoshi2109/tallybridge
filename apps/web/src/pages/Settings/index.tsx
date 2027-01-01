import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Building2, Plus, Trash2, Database, PlugZap, Settings2, Loader2, CheckCircle2, AlertCircle, ExternalLink, GitCommit, RefreshCw, Download } from 'lucide-react'
import toast from 'react-hot-toast'
import { api } from '../../services/api'
import { companiesService } from '../../services/companies'
import { useAppStore } from '../../store/appStore'
import { PageHeader, SectionCard } from '../../components/ui'
import { useEngineStatus } from '../../hooks/useEngineStatus'
import { useUpdateCheck } from '../../hooks/useUpdateCheck'
import type { TallyVersion } from '../../types'

export default function Settings() {
  const queryClient = useQueryClient()
  const { activeCompany, setActiveCompany } = useAppStore()

  const { build } = useEngineStatus(activeCompany?.id)
  const updateCheck = useUpdateCheck()

  const [newCompanyName, setNewCompanyName] = useState('')
  const [newTallyVersion, setNewTallyVersion] = useState<TallyVersion>('PRIME')

  const [tallyHost, setTallyHost] = useState('127.0.0.1')
  const [tallyPort, setTallyPort] = useState('9000')
  const [tallyInfo, setTallyInfo] = useState<string | null>(null)
  const [connectSummary, setConnectSummary] = useState<
    { company_id: string; company_name: string; files: number; transactions: number; vouchers: number }[]
  >([])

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
      const existing: string[] = data.existing ?? []
      const summary = (data.data_summary ?? []) as {
        company_id: string
        company_name: string
        files: number
        transactions: number
        vouchers: number
      }[]
      const label = `Connected to Tally at ${tallyHost}:${tallyPort}`

      await queryClient.invalidateQueries({ queryKey: ['companies'] })
      // Refresh the workspace queries so previously-uploaded data shows right away.
      queryClient.invalidateQueries({ queryKey: ['files'] })
      queryClient.invalidateQueries({ queryKey: ['transactions'] })
      queryClient.invalidateQueries({ queryKey: ['vouchers'] })

      // Pull the full chart of accounts (all bank accounts + ledgers) for the
      // company that stays active after reconnecting.
      if (activeCompany) {
        api
          .post('/ledgers/sync', { company_id: activeCompany.id, tally_version: activeCompany.tally_version })
          .then((r) => {
            if (r.data?.success !== false) queryClient.invalidateQueries({ queryKey: ['ledgers'] })
          })
          .catch(() => {
            /* Ledger sync is best-effort here; the manual sync button reports errors. */
          })
      }

      setConnectSummary(summary)
      const savedFiles = summary.reduce((n, s) => n + s.files, 0)
      const savedTxns = summary.reduce((n, s) => n + s.transactions, 0)
      const kept = savedFiles
        ? ` · kept ${savedFiles} past file(s), ${savedTxns} transaction(s)`
        : ''

      if (imported.length > 0) {
        const list = await companiesService.list()
        const match = list.find((c) => imported.includes(c.name))
        if (!activeCompany && (match || list[0])) setActiveCompany(match ?? list[0])
        setTallyInfo(`${label} · Imported ${imported.length} company(ies) from Tally: ${imported.join(', ')}${kept}`)
        toast.success(`Connected! Imported ${imported.length} company(ies) from Tally.`)
      } else {
        setTallyInfo(`${label}${kept}`)
        toast.success(existing.length ? 'Reconnected — your saved data is intact.' : 'Connected to Tally!')
      }
    },
    onError: () => {
      setTallyInfo(null)
      setConnectSummary([])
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
    <div className="mx-auto max-w-4xl space-y-6">
      <PageHeader
        eyebrow="Workspace"
        title="Settings"
        description="Manage companies, Tally connection settings, and local database backups."
        icon={Settings2}
      />

      {/* Company Management */}
      <SectionCard
        icon={Building2}
        title="Companies"
        description="Add a company or switch the active one. Connecting to Tally imports them automatically."
      >
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (newCompanyName.trim()) createCompanyMutation.mutate()
          }}
          className="grid grid-cols-1 gap-3 sm:grid-cols-3"
        >
          <div className="sm:col-span-1">
            <label htmlFor="company-name" className="label">Company name</label>
            <input
              id="company-name"
              type="text"
              placeholder="e.g. Acme Traders Pvt Ltd"
              value={newCompanyName}
              onChange={(e) => setNewCompanyName(e.target.value)}
              className="input"
              required
            />
          </div>
          <div className="sm:col-span-1">
            <label htmlFor="company-version" className="label">Tally version</label>
            <select
              id="company-version"
              value={newTallyVersion}
              onChange={(e) => setNewTallyVersion(e.target.value as TallyVersion)}
              className="input"
            >
              <option value="PRIME">TallyPrime</option>
              <option value="ERP9">Tally.ERP 9</option>
            </select>
          </div>
          <div className="flex items-end">
            <button type="submit" disabled={createCompanyMutation.isPending} className="btn-primary w-full">
              {createCompanyMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Plus className="h-4 w-4" />}
              Add Company
            </button>
          </div>
        </form>

        <div className="mt-4 divide-y divide-slate-100 overflow-hidden rounded-xl border border-slate-200">
          {companies.map((c) => {
            const isActive = activeCompany?.id === c.id
            return (
              <div key={c.id} className="flex items-center justify-between gap-3 px-4 py-3 transition-colors hover:bg-slate-50/70">
                <div className="min-w-0">
                  <p className="flex items-center gap-2 text-sm font-medium text-slate-900">
                    <span className="truncate">{c.name}</span>
                    {isActive && <span className="badge badge-blue">Active</span>}
                  </p>
                  <p className="text-xs text-slate-500">
                    {c.tally_version === 'PRIME' ? 'TallyPrime XML' : 'Tally.ERP 9 XML'}
                  </p>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  {!isActive && (
                    <button onClick={() => setActiveCompany(c)} className="btn-secondary btn-sm">
                      Switch
                    </button>
                  )}
                  <button
                    onClick={() => deleteCompanyMutation.mutate(c.id)}
                    className="grid h-8 w-8 place-items-center rounded-lg text-slate-400 transition-colors hover:bg-rose-50 hover:text-rose-600"
                    aria-label={`Delete ${c.name}`}
                    title="Delete company"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            )
          })}
          {companies.length === 0 && (
            <div className="px-4 py-10 text-center">
              <Building2 className="mx-auto h-7 w-7 text-slate-300" />
              <p className="mt-2 text-sm font-medium text-slate-600">No companies yet</p>
              <p className="text-xs text-slate-400">Add one above, or connect to Tally to import them automatically.</p>
            </div>
          )}
        </div>
      </SectionCard>

      {/* Tally Connection */}
      <SectionCard
        icon={PlugZap}
        title="Tally Connection"
        description="Point TallyBridge at the Tally instance running on this machine."
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="tally-host" className="label">Host</label>
            <input
              id="tally-host"
              className="input"
              value={tallyHost}
              onChange={(e) => setTallyHost(e.target.value)}
            />
            <p className="field-hint">Use 127.0.0.1 when Tally runs on this computer.</p>
          </div>
          <div>
            <label htmlFor="tally-port" className="label">Port</label>
            <input
              id="tally-port"
              className="input"
              value={tallyPort}
              onChange={(e) => setTallyPort(e.target.value)}
            />
            <p className="field-hint">Default XML/HTTP port is 9000.</p>
          </div>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            onClick={() => connectMutation.mutate()}
            disabled={connectMutation.isPending}
            className="btn-primary"
          >
            {connectMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <PlugZap className="h-4 w-4" />}
            {connectMutation.isPending ? 'Testing…' : 'Test Connection'}
          </button>
          {tallyInfo && (
            <span className="inline-flex items-center gap-1.5 text-sm font-medium text-emerald-600">
              <CheckCircle2 className="h-4 w-4" />
              {tallyInfo}
            </span>
          )}
        </div>
        {connectSummary.length > 0 && (
          <div className="mt-4 overflow-hidden rounded-xl border border-slate-200">
            <div className="border-b border-slate-100 bg-slate-50/70 px-4 py-2 text-xs font-semibold text-slate-600">
              Saved on this machine — kept across reconnects
            </div>
            <table className="w-full text-xs">
              <thead className="border-b border-slate-100 text-slate-500">
                <tr>
                  <th className="px-4 py-2 text-left font-semibold">Company</th>
                  <th className="px-4 py-2 text-right font-semibold">Files</th>
                  <th className="px-4 py-2 text-right font-semibold">Transactions</th>
                  <th className="px-4 py-2 text-right font-semibold">Vouchers</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {connectSummary.map((s) => (
                  <tr key={s.company_id}>
                    <td className="px-4 py-2 font-medium text-slate-700">{s.company_name}</td>
                    <td className="px-4 py-2 text-right tabular-nums text-slate-600">{s.files}</td>
                    <td className="px-4 py-2 text-right tabular-nums text-slate-600">{s.transactions}</td>
                    <td className="px-4 py-2 text-right tabular-nums text-slate-600">{s.vouchers}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="mt-3 flex items-start gap-2 rounded-xl border border-slate-200 bg-slate-50/70 px-3 py-2.5 text-xs text-slate-500">
          <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
          <span>
            If the connection fails, confirm TallyPrime / ERP 9 is open with a company loaded and the XML/HTTP interface
            enabled (F1 → Settings → Advanced Configuration).
          </span>
        </div>
      </SectionCard>

      {/* Backup & API info */}
      <SectionCard
        icon={Database}
        title="Database & API"
        description="Local SQLite persistence with an interactive API explorer."
      >
        <p className="text-sm text-slate-500">
          FastAPI backend running with SQLite persistence. Interactive API docs are available at{' '}
          <a
            href="/docs"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 font-medium text-brand-600 hover:underline"
          >
            /docs
            <ExternalLink className="h-3 w-3" />
          </a>{' '}
          (or <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">http://127.0.0.1:8765/docs</code>).
        </p>
        <button
          onClick={() => backupMutation.mutate()}
          disabled={backupMutation.isPending}
          className="btn-secondary mt-4"
        >
          {backupMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Database className="h-4 w-4" />}
          {backupMutation.isPending ? 'Creating backup…' : 'Create Database Backup'}
        </button>
      </SectionCard>

      {/* About & Updates — shows which GitHub push is installed and if a newer one exists */}
      <SectionCard
        icon={GitCommit}
        title="About & Updates"
        description="Which GitHub push is installed, and whether a newer build is available."
        actions={
          <button
            onClick={() => updateCheck.refetch()}
            disabled={updateCheck.isFetching}
            className="btn-secondary btn-sm"
          >
            {updateCheck.isFetching ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
            Check for updates
          </button>
        }
      >
        <dl className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2">
          <div>
            <dt className="text-xs font-semibold uppercase tracking-wider text-slate-400">Version</dt>
            <dd className="mt-0.5 text-sm font-medium text-slate-800">v{build?.version ?? '—'}</dd>
          </div>
          <div>
            <dt className="text-xs font-semibold uppercase tracking-wider text-slate-400">Installed commit</dt>
            <dd className="mt-0.5 break-all font-mono text-sm text-slate-800">{build?.commit ?? 'unknown'}</dd>
          </div>
          <div>
            <dt className="text-xs font-semibold uppercase tracking-wider text-slate-400">Branch</dt>
            <dd className="mt-0.5 text-sm font-medium text-slate-800">{build?.branch ?? '—'}</dd>
          </div>
          <div>
            <dt className="text-xs font-semibold uppercase tracking-wider text-slate-400">Commit date</dt>
            <dd className="mt-0.5 text-sm font-medium text-slate-800">
              {build?.commit_date ? new Date(build.commit_date).toLocaleString() : '—'}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-semibold uppercase tracking-wider text-slate-400">Build source</dt>
            <dd className="mt-0.5 text-sm font-medium capitalize text-slate-800">{build?.source ?? '—'}</dd>
          </div>
          <div>
            <dt className="text-xs font-semibold uppercase tracking-wider text-slate-400">Installed at</dt>
            <dd className="mt-0.5 text-sm font-medium text-slate-800">
              {build?.installed_at ? new Date(build.installed_at).toLocaleString() : '—'}
            </dd>
          </div>
        </dl>

        {updateCheck.data && (
          <div className="mt-5">
            {updateCheck.data.update_available === true ? (
              <div className="rounded-xl border border-brand-200 bg-brand-50/70 p-4">
                <div className="flex items-start gap-2.5">
                  <Download className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-brand-800">A newer build is available</p>
                    <p className="mt-0.5 text-xs text-brand-700">
                      Latest on <span className="font-medium">{updateCheck.data.branch}</span>:{' '}
                      <span className="font-mono">{updateCheck.data.latest?.commit_short}</span>
                      {updateCheck.data.latest?.commit_date
                        ? ` · ${new Date(updateCheck.data.latest.commit_date).toLocaleString()}`
                        : ''}
                    </p>
                    {updateCheck.data.latest?.commit_message && (
                      <p className="mt-1 truncate text-xs text-brand-700/80">{updateCheck.data.latest.commit_message}</p>
                    )}
                    <p className="mt-2 text-xs text-brand-700">
                      Run <span className="font-medium">TallyBridge-Setup.exe</span> to update — your companies,
                      database and uploads are kept intact.
                    </p>
                    {build?.repo && (
                      <a
                        href={`https://github.com/${build.repo}/commits/${updateCheck.data.branch}`}
                        target="_blank"
                        rel="noreferrer"
                        className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-brand-700 hover:underline"
                      >
                        View changes on GitHub
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                  </div>
                </div>
              </div>
            ) : updateCheck.data.update_available === false ? (
              <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50/70 px-3 py-2.5 text-xs font-medium text-emerald-700">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                <span>
                  You're on the latest build
                  {updateCheck.data.latest?.commit_short ? ` (${updateCheck.data.latest.commit_short})` : ''}.
                </span>
              </div>
            ) : (
              <div className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50/70 px-3 py-2.5 text-xs font-medium text-amber-700">
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{updateCheck.data.message || 'Could not check for updates right now.'}</span>
              </div>
            )}
            <p className="mt-2 text-[11px] text-slate-400">
              Last checked {new Date(updateCheck.data.checked_at).toLocaleTimeString()} · auto-checks every 30 minutes.
            </p>
          </div>
        )}
      </SectionCard>
    </div>
  )
}
