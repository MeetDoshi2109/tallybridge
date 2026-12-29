import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'
import {
  Printer,
  PlugZap,
  LayoutDashboard,
  Upload,
  List,
  BookOpen,
  FileCheck,
  GitMerge,
  Clock,
  Settings as SettingsIcon,
  Download,
  ArrowRight,
  CheckCircle2,
  AlertCircle,
  Loader2,
  Server,
} from 'lucide-react'
import { api } from '../../services/api'

const CONNECT_STEPS = [
  {
    title: 'Connect — your Tally company imports automatically',
    detail:
      'Use the live connection tester below (or Settings → Tally Connection). Enter host 127.0.0.1 and port 9000, then hit Test Connection. On a successful connection the company loaded in Tally is imported into TallyBridge automatically, so you don\'t have to add it by hand. Pick the matching Tally version (TallyPrime or Tally.ERP 9) if you add one manually instead.',
    link: { href: '/settings', label: 'Open Settings' },
  },
  {
    title: 'Open Tally on the same machine',
    detail:
      'Launch TallyPrime / Tally.ERP 9 and load the company you want to post into. TallyBridge talks to the Tally instance running on this computer.',
  },
  {
    title: 'Enable the XML / HTTP interface in Tally',
    detail:
      'In Tally go to Gateway of Tally → F1 (Help) → Settings → Advanced Configuration. Turn on "Enable ODBC/HTTP/XML" (TallyPrime also needs "TallyPrime acts as a server" under Client/Server configuration) and note the port — the default is 9000.',
  },
  {
    title: 'Point TallyBridge at Tally',
    detail:
      'Use the live connection tester below (or Settings → Tally Connection). Enter host 127.0.0.1 and port 9000, then hit Test Connection.',
  },
  {
    title: 'Import your first statement',
    detail:
      'Open Import, drop a bank statement (PDF / Excel / CSV) or load the bundled HDFC or SBI sample to try the full pipeline end to end.',
    link: { href: '/import', label: 'Open Import Center' },
  },
  {
    title: 'Review, map and export',
    detail:
      'Approve transactions, generate balanced vouchers, then download Tally XML — or push directly into Tally and confirm in the Import History log.',
    link: { href: '/vouchers', label: 'Open Voucher Register' },
  },
]

const FEATURES = [
  {
    name: 'Dashboard',
    href: '/dashboard',
    icon: LayoutDashboard,
    tagline: 'Executive overview of your whole workflow.',
    points: [
      'KPI cards: uploaded files, extracted transactions, pending vouchers, imported vouchers',
      'Inflow vs Outflow and Review Pipeline charts',
      'One-click shortcuts into the 3-step workflow',
    ],
  },
  {
    name: 'Import Center',
    href: '/import',
    icon: Upload,
    tagline: 'Extract transactions from any Indian bank statement.',
    points: [
      'Drag & drop PDF, XLSX, XLS or CSV — or load the HDFC / SBI samples',
      'Choose Bank Statement or Excel Accounting source type',
      'Reprocess or delete uploaded files and track extraction status',
    ],
  },
  {
    name: 'Transaction Workbench',
    href: '/transactions',
    icon: List,
    tagline: 'Clean, classify and approve every extracted line.',
    points: [
      'Auto-Classify narrations and detect Payment / Receipt / Contra',
      'Search, filter by status / voucher / amount, and sort',
      'Group by party for bulk suspense clearing, or bulk-assign a ledger',
      '1-Click Approve & Generate to create balanced vouchers',
      'Export CSV, Excel, PDF or JSON',
    ],
  },
  {
    name: 'Ledger Mapping',
    href: '/ledger-mapping',
    icon: BookOpen,
    tagline: 'Teach TallyBridge your chart of accounts.',
    points: [
      'Create ledgers and assign them to Tally parent groups',
      'Build narration → ledger automation rules with a confidence score',
      'Rules are applied automatically during classification',
    ],
  },
  {
    name: 'Voucher Register',
    href: '/vouchers',
    icon: FileCheck,
    tagline: 'Verify balanced double-entry vouchers before posting.',
    points: [
      'Expand any voucher to inspect its debit / credit ledger entries',
      'Approve, reject or bulk-approve',
      'Download Tally XML, run a Dry Run, or Push to Tally live',
      'Export CSV, Excel, PDF or JSON',
    ],
  },
  {
    name: 'Bank Reconciliation',
    href: '/reconciliation',
    icon: GitMerge,
    tagline: 'Match statements against what actually landed in Tally.',
    points: [
      'Run Reconciliation to match approved transactions to imported vouchers',
      'See matched vs unmatched lines at a glance',
    ],
  },
  {
    name: 'Import History',
    href: '/history',
    icon: Clock,
    tagline: 'Full audit trail of every batch sent to Tally.',
    points: [
      'Per-batch submitted / imported / failed counts',
      'Batch status (Imported, Partial, Failed) and last Tally response',
    ],
  },
  {
    name: 'Settings',
    href: '/settings',
    icon: SettingsIcon,
    tagline: 'Companies, connection and backups.',
    points: [
      'Add, switch and delete companies',
      'Test the Tally host / port connection',
      'Create local SQLite database backups and open API docs at /docs',
    ],
  },
]

export default function Guide() {
  const [tallyHost, setTallyHost] = useState('127.0.0.1')
  const [tallyPort, setTallyPort] = useState('9000')

  const connectMutation = useMutation({
    mutationFn: () => api.post('/tally/connect', { host: tallyHost, port: Number(tallyPort) }),
  })

  const importedCompanies: string[] = connectMutation.data?.data?.data?.imported ?? []

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Setup &amp; Feature Guide</h1>
          <p className="mt-1 text-sm text-slate-500">
            Connect to Tally step by step, then learn what every page in TallyBridge does.
          </p>
        </div>
        <button onClick={() => window.print()} className="btn-secondary print:hidden">
          <Printer className="h-4 w-4" />
          Print / Save as PDF
        </button>
      </div>

      {/* Step-by-step: Connect to Tally */}
      <div className="card space-y-4">
        <div className="flex items-center gap-2">
          <Server className="h-5 w-5 text-brand-600" />
          <h2 className="text-base font-semibold text-slate-900">Connect to Tally in 6 steps</h2>
        </div>
        <ol className="space-y-3">
          {CONNECT_STEPS.map((step, i) => (
            <li key={step.title} className="flex gap-3">
              <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-brand-50 text-xs font-bold text-brand-700 ring-1 ring-inset ring-brand-600/20">
                {i + 1}
              </span>
              <div className="min-w-0">
                <p className="text-sm font-semibold text-slate-800">{step.title}</p>
                <p className="mt-0.5 text-sm leading-relaxed text-slate-500">{step.detail}</p>
                {step.link && (
                  <Link
                    to={step.link.href}
                    className="mt-1 inline-flex items-center gap-1 text-xs font-semibold text-brand-600 hover:underline print:hidden"
                  >
                    {step.link.label}
                    <ArrowRight className="h-3 w-3" />
                  </Link>
                )}
              </div>
            </li>
          ))}
        </ol>
      </div>

      {/* Live connection tester */}
      <div className="card space-y-4">
        <div className="flex items-center gap-2">
          <PlugZap className="h-5 w-5 text-brand-600" />
          <h2 className="text-base font-semibold text-slate-900">Test your Tally connection</h2>
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="sm:col-span-1">
            <label className="mb-1 block text-xs font-medium text-slate-600">Host</label>
            <input className="input" value={tallyHost} onChange={(e) => setTallyHost(e.target.value)} />
          </div>
          <div className="sm:col-span-1">
            <label className="mb-1 block text-xs font-medium text-slate-600">Port</label>
            <input className="input" value={tallyPort} onChange={(e) => setTallyPort(e.target.value)} />
          </div>
          <div className="flex items-end">
            <button
              onClick={() => connectMutation.mutate()}
              disabled={connectMutation.isPending}
              className="btn-primary w-full print:hidden"
            >
              {connectMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <PlugZap className="h-4 w-4" />}
              {connectMutation.isPending ? 'Testing…' : 'Test Connection'}
            </button>
          </div>
        </div>

        {connectMutation.isSuccess && (
          <div className="flex items-start gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm font-medium text-emerald-700">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            <div>
              <p>Connected to Tally at {tallyHost}:{tallyPort}</p>
              {importedCompanies.length > 0 && (
                <p className="mt-0.5 font-normal text-emerald-600">
                  Imported {importedCompanies.length} company(ies) from Tally: {importedCompanies.join(', ')}
                </p>
              )}
            </div>
          </div>
        )}
        {connectMutation.isError && (
          <div className="flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm font-medium text-rose-700">
            <AlertCircle className="h-4 w-4" />
            Could not reach Tally — make sure TallyPrime / ERP 9 is running and the XML port is enabled.
          </div>
        )}
      </div>

      {/* Feature reference */}
      <div className="space-y-3">
        <h2 className="text-base font-semibold text-slate-900">Using every feature</h2>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {FEATURES.map((f) => (
            <div key={f.name} className="card flex flex-col p-5">
              <div className="flex items-center gap-2.5">
                <div className="rounded-lg bg-brand-50 p-2 text-brand-600 ring-1 ring-inset ring-brand-600/15">
                  <f.icon className="h-4 w-4" />
                </div>
                <p className="text-sm font-semibold text-slate-900">{f.name}</p>
              </div>
              <p className="mt-2 text-sm text-slate-500">{f.tagline}</p>
              <ul className="mt-3 space-y-1.5">
                {f.points.map((p) => (
                  <li key={p} className="flex gap-2 text-sm text-slate-600">
                    <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-500" />
                    <span>{p}</span>
                  </li>
                ))}
              </ul>
              <Link
                to={f.href}
                className="mt-4 inline-flex items-center gap-1 text-xs font-semibold text-brand-600 hover:underline print:hidden"
              >
                Open {f.name}
                <ArrowRight className="h-3 w-3" />
              </Link>
            </div>
          ))}
        </div>
      </div>

      {/* Exports highlight */}
      <div className="card space-y-3">
        <div className="flex items-center gap-2">
          <Download className="h-5 w-5 text-brand-600" />
          <h2 className="text-base font-semibold text-slate-900">Export options</h2>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="rounded-lg border border-slate-200 bg-slate-50/50 p-4">
            <p className="text-sm font-semibold text-slate-800">Transactions &amp; Vouchers</p>
            <p className="mt-1 text-sm text-slate-500">
              Use the <span className="font-medium text-slate-700">Export</span> menu to download{' '}
              <span className="font-medium text-slate-700">CSV, Excel, PDF or JSON</span>.
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50/50 p-4">
            <p className="text-sm font-semibold text-slate-800">Tally XML</p>
            <p className="mt-1 text-sm text-slate-500">
              On Vouchers, <span className="font-medium text-slate-700">Download XML</span> produces the balanced
              double-entry file ready to import into Tally.
            </p>
          </div>
        </div>
      </div>

      {/* End-to-end workflow */}
      <div className="card space-y-3">
        <h2 className="text-base font-semibold text-slate-900">End-to-end workflow</h2>
        <ol className="space-y-2">
          {[
            'Settings → add your company and test the Tally connection.',
            'Import → upload a bank statement (or load a sample).',
            'Transactions → Auto-Classify, review and approve lines.',
            'Ledger Mapping → fine-tune narration rules for accuracy.',
            'Vouchers → 1-Click Approve & Generate, verify balance, download XML or push to Tally.',
            'Reconciliation → match statements against imported vouchers.',
            'Import History → confirm every batch that reached Tally.',
          ].map((line, i) => (
            <li key={line} className="flex gap-3">
              <span className="text-sm font-bold tabular-nums text-brand-600">{String(i + 1).padStart(2, '0')}</span>
              <span className="text-sm text-slate-600">{line}</span>
            </li>
          ))}
        </ol>
      </div>

      {/* Troubleshooting */}
      <div className="card space-y-3">
        <div className="flex items-center gap-2">
          <AlertCircle className="h-5 w-5 text-amber-500" />
          <h2 className="text-base font-semibold text-slate-900">Troubleshooting</h2>
        </div>
        <ul className="space-y-2 text-sm text-slate-600">
          <li>• <span className="font-medium text-slate-700">Connection fails:</span> confirm Tally is open, a company is loaded, and the XML/HTTP interface + port (default 9000) are enabled.</li>
          <li>• <span className="font-medium text-slate-700">Engine offline:</span> start it with <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">.\start_web.ps1</code>.</li>
          <li>• <span className="font-medium text-slate-700">No transactions after import:</span> check the file status on Import and reprocess it.</li>
          <li>• <span className="font-medium text-slate-700">Push fails with &ldquo;Voucher date is missing&rdquo;:</span> this means the voucher date falls outside the company&rsquo;s active period in Tally. Open Tally, press <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">Alt+F2</code> (Change Period) and set it to include your voucher dates, then retry the push. Note: the educational/student edition of Tally only accepts the 1st, 2nd and last day of each month.</li>
          <li>• <span className="font-medium text-slate-700">Push fails with a missing ledger:</span> re-run the push (missing ledger masters are created automatically) or create the ledger manually in Tally first.</li>
        </ul>
      </div>
    </div>
  )
}
