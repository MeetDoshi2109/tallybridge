import { useState, useCallback, useEffect, useMemo, useRef } from 'react'
import { useDropzone } from 'react-dropzone'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Upload, FileText, X, Trash2, Sparkles, CheckCircle2, AlertCircle, Loader2, RefreshCw, Lock, KeyRound, Landmark } from 'lucide-react'
import { Link } from 'react-router-dom'
import toast from 'react-hot-toast'
import { clsx } from 'clsx'
import { filesService, type UploadedFile } from '../../services/files'
import { api } from '../../services/api'
import { useAppStore } from '../../store/appStore'
import { PageHeader, SectionCard, EmptyState } from '../../components/ui'
import PasswordPrompt from '../../components/PasswordPrompt'
import LedgerPicker from '../../components/LedgerPicker'

const ACCEPTED = {
  'application/pdf': ['.pdf'],
  'application/vnd.ms-excel': ['.xls'],
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
  'text/csv': ['.csv'],
}

/** A password-protected file awaiting its password before it can be processed. */
interface PasswordRequest {
  fileId: string
  filename: string
  ocrEnabled: boolean
}

export default function Import() {
  const { activeCompany } = useAppStore()
  const queryClient = useQueryClient()
  const [sourceType, setSourceType] = useState<'BANK_STATEMENT' | 'EXCEL_ACCOUNTING'>('BANK_STATEMENT')
  const [files, setFiles] = useState<File[]>([])
  const [uploading, setUploading] = useState(false)
  const [passwordQueue, setPasswordQueue] = useState<PasswordRequest[]>([])
  const [passwordError, setPasswordError] = useState<string | null>(null)
  const [submittingPassword, setSubmittingPassword] = useState(false)
  const [bankLedger, setBankLedger] = useState('')
  const [bankAccount, setBankAccount] = useState('')
  const autoSyncedRef = useRef<Set<string>>(new Set())

  const { data: uploadedFiles = [], isLoading } = useQuery({
    queryKey: ['files', activeCompany?.id],
    queryFn: () => filesService.list(activeCompany?.id),
    refetchInterval: 4000,
  })

  // Bank ledgers pulled from the open Tally company (group "Bank Accounts").
  const { data: ledgers = [] } = useQuery<{ id: string; ledger_name: string; parent_group?: string | null }[]>({
    queryKey: ['ledgers', activeCompany?.id],
    queryFn: () =>
      api.get('/ledgers', { params: activeCompany ? { company_id: activeCompany.id } : undefined }).then((r) => r.data.data ?? []),
    enabled: !!activeCompany,
  })

  const bankLedgerOptions = useMemo(
    () =>
      ledgers
        .filter((l) => (l.parent_group ?? '').toLowerCase().includes('bank'))
        .map((l) => ({ name: l.ledger_name, group: l.parent_group ?? undefined })),
    [ledgers]
  )

  // Pull the latest ledgers from Tally once per company so newly created bank
  // ledgers show up in the selector without a manual sync.
  useEffect(() => {
    if (!activeCompany || autoSyncedRef.current.has(activeCompany.id)) return
    autoSyncedRef.current.add(activeCompany.id)
    api
      .post('/ledgers/sync', { company_id: activeCompany.id, tally_version: activeCompany.tally_version })
      .then((res) => {
        if (res.data.success !== false) queryClient.invalidateQueries({ queryKey: ['ledgers'] })
      })
      .catch(() => {
        // Tally may not be running — syncing is retried from the Transactions view.
      })
  }, [activeCompany, queryClient])

  const onDrop = useCallback((accepted: File[]) => {
    setFiles((prev) => [...prev, ...accepted])
  }, [])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: ACCEPTED,
    multiple: true,
  })

  const removeFile = (index: number) => {
    setFiles((prev) => prev.filter((_, i) => i !== index))
  }

  const uploadAndProcess = async (toUpload: File[]) => {
    if (!activeCompany) {
      toast.error('Please select or create a company in Settings first.')
      return
    }
    setUploading(true)
    try {
      const pendingPasswords: PasswordRequest[] = []
      let queued = 0
      for (const file of toUpload) {
        const bank =
          sourceType === 'BANK_STATEMENT' && (bankLedger.trim() || bankAccount.trim())
            ? { bankLedger: bankLedger.trim(), accountNumber: bankAccount.trim() }
            : undefined
        const res = await filesService.upload(activeCompany.id, file, sourceType, bank)
        const ocrEnabled = file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf')
        if (res.password_required) {
          // Detected as encrypted during upload — ask for the password instead of
          // starting a job that would immediately stall on the lock.
          pendingPasswords.push({ fileId: res.file_id, filename: file.name, ocrEnabled })
        } else {
          await filesService.process(res.file_id, { ocr_enabled: ocrEnabled })
          queued += 1
        }
      }
      if (queued > 0) {
        toast.success(`${queued} file(s) uploaded and queued for extraction.`)
      }
      if (pendingPasswords.length > 0) {
        setPasswordError(null)
        setPasswordQueue(pendingPasswords)
      }
      setFiles([])
      queryClient.invalidateQueries({ queryKey: ['files'] })
      queryClient.invalidateQueries({ queryKey: ['transactions'] })
      queryClient.invalidateQueries({ queryKey: ['engine-status'] })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Upload failed.')
    } finally {
      setUploading(false)
    }
  }

  const handleLoadSample = async (bank: 'hdfc' | 'sbi') => {
    try {
      const sample = await filesService.fetchSampleFile(bank)
      setSourceType('BANK_STATEMENT')
      await uploadAndProcess([sample])
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to load sample.')
    }
  }

  const handleDelete = async (fileId: string) => {
    try {
      await filesService.remove(fileId)
      toast.success('File deleted')
      queryClient.invalidateQueries({ queryKey: ['files'] })
      queryClient.invalidateQueries({ queryKey: ['transactions'] })
      queryClient.invalidateQueries({ queryKey: ['engine-status'] })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Delete failed')
    }
  }

  // Reflect a started job immediately: the backend flips the file to PROCESSING
  // as soon as the request is accepted, but the list only re-renders on its next
  // refetch. Updating the cache optimistically stops the row showing its old
  // status (e.g. "Password required") until the poll catches up.
  const markFileProcessing = (fileId: string) => {
    queryClient.setQueryData<UploadedFile[]>(['files', activeCompany?.id], (prev) =>
      prev?.map((f) =>
        f.file_id === fileId
          ? { ...f, status: 'PROCESSING', progress: 0, stage: 'Queued', error_message: null }
          : f
      )
    )
  }

  const handleReprocess = async (file: UploadedFile) => {
    if (file.status === 'PASSWORD_REQUIRED') {
      openPasswordPrompt(file)
      return
    }
    try {
      await filesService.process(file.file_id, { ocr_enabled: file.file_type === 'PDF' })
      markFileProcessing(file.file_id)
      toast.success('Re-extraction started')
      queryClient.invalidateQueries({ queryKey: ['files'] })
      queryClient.invalidateQueries({ queryKey: ['transactions'] })
      queryClient.invalidateQueries({ queryKey: ['engine-status'] })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Reprocess failed')
    }
  }

  const openPasswordPrompt = (file: UploadedFile) => {
    setPasswordError(null)
    setPasswordQueue([{ fileId: file.file_id, filename: file.filename, ocrEnabled: file.file_type === 'PDF' }])
  }

  const submitPassword = async (password: string) => {
    const current = passwordQueue[0]
    if (!current) return
    setSubmittingPassword(true)
    setPasswordError(null)
    try {
      // The password is passed straight through to the unlock request and is not
      // retained anywhere in this component.
      await filesService.process(current.fileId, { ocr_enabled: current.ocrEnabled, password })
      // Flip the row out of "Password required" straight away instead of waiting
      // for the next list poll to notice the status changed on the server.
      markFileProcessing(current.fileId)
      toast.success(`${current.filename} unlocked and queued for extraction.`)
      setPasswordQueue((q) => q.slice(1))
      queryClient.invalidateQueries({ queryKey: ['files'] })
      queryClient.invalidateQueries({ queryKey: ['transactions'] })
      queryClient.invalidateQueries({ queryKey: ['engine-status'] })
    } catch (err) {
      // Wrong password (or any decrypt failure) keeps the dialog open so the user
      // can retry immediately, without re-uploading the file.
      setPasswordError(err instanceof Error ? err.message : 'That password did not work. Please try again.')
    } finally {
      setSubmittingPassword(false)
    }
  }

  const cancelPassword = () => {
    const current = passwordQueue[0]
    setPasswordError(null)
    setPasswordQueue([])
    if (current) {
      toast('Password entry cancelled — the file is still loaded. Use Unlock to try again.', { icon: '🔒' })
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Workspace"
        title="Import Documents"
        description="Upload bank statements or accounting Excel files to extract and classify transactions."
        icon={Upload}
        actions={
          <>
            <button onClick={() => handleLoadSample('hdfc')} disabled={uploading || !activeCompany} className="btn-secondary">
              <Sparkles className="h-4 w-4 text-brand-600" />
              Try HDFC Sample
            </button>
            <button onClick={() => handleLoadSample('sbi')} disabled={uploading || !activeCompany} className="btn-secondary">
              <Sparkles className="h-4 w-4 text-brand-600" />
              Try SBI Sample
            </button>
          </>
        }
      />

      {/* Upload card */}
      <SectionCard title="New upload" description="Choose a document type, then drop your files below.">
        <div className="space-y-5">
          <div>
            <p className="label">Document type</p>
            <div className="inline-flex flex-wrap gap-1 rounded-xl border border-slate-200 bg-slate-50 p-1">
              {(['BANK_STATEMENT', 'EXCEL_ACCOUNTING'] as const).map((type) => (
                <button
                  key={type}
                  onClick={() => setSourceType(type)}
                  className={clsx(
                    'rounded-lg px-4 py-2 text-sm font-semibold transition-colors',
                    sourceType === type
                      ? 'bg-white text-brand-700 shadow-xs ring-1 ring-inset ring-slate-200'
                      : 'text-slate-500 hover:text-slate-800'
                  )}
                >
                  {type === 'BANK_STATEMENT' ? 'Bank Statement (PDF / Excel / CSV)' : 'Excel Accounting Sheet'}
                </button>
              ))}
            </div>
          </div>

          {/* Bank selection — the statement's bank, chosen from Tally's ledgers. */}
          {sourceType === 'BANK_STATEMENT' && (
            <div className="rounded-2xl border border-slate-200 bg-slate-50/60 p-4">
              <div className="mb-3 flex items-center gap-2">
                <Landmark className="h-4 w-4 text-brand-500" />
                <div>
                  <p className="text-sm font-semibold text-slate-800">Which bank is this statement from?</p>
                  <p className="text-xs text-slate-500">
                    Pick the bank ledger from Tally. Leave blank to let it be detected automatically.
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap items-end gap-3">
                <div className="min-w-[16rem] flex-1">
                  <label className="label mb-1 block">Bank (from Tally)</label>
                  <LedgerPicker
                    value={bankLedger}
                    options={bankLedgerOptions}
                    onChange={setBankLedger}
                    ariaLabel="Bank ledger"
                    emptyLabel="Search bank ledger…"
                    placeholder="Search bank ledger…"
                    allowCustom
                  />
                  {bankLedgerOptions.length === 0 && (
                    <p className="mt-1 text-[11px] text-slate-400">
                      No bank ledgers found yet — they load automatically from Tally, or you can type one.
                    </p>
                  )}
                </div>
                <div className="w-48">
                  <label className="label mb-1 block">Account number</label>
                  <input
                    type="text"
                    value={bankAccount}
                    onChange={(e) => setBankAccount(e.target.value)}
                    placeholder="e.g. 1234567890"
                    className="input"
                    aria-label="Account number"
                  />
                </div>
                {(bankLedger || bankAccount) && (
                  <button
                    type="button"
                    onClick={() => {
                      setBankLedger('')
                      setBankAccount('')
                    }}
                    className="text-xs font-semibold text-slate-500 transition-colors hover:text-brand-600"
                  >
                    Clear
                  </button>
                )}
              </div>
            </div>
          )}

          <div
            {...getRootProps()}
            className={clsx(
              'flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed p-10 text-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/40',
              isDragActive ? 'border-brand-400 bg-brand-50' : 'border-slate-300 bg-slate-50/50 hover:border-brand-300 hover:bg-brand-50/40'
            )}
          >
            <input {...getInputProps()} />
            <span className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-white text-slate-400 shadow-xs ring-1 ring-inset ring-slate-200">
              <Upload className="h-5 w-5" />
            </span>
            <p className="text-sm font-semibold text-slate-700">
              {isDragActive ? 'Drop files here' : 'Drag & drop files here, or click to browse'}
            </p>
            <p className="mt-1 text-xs text-slate-400">Supports PDF, XLSX, XLS, CSV</p>
          </div>

          {files.length > 0 && (
            <ul className="space-y-2">
              {files.map((file, i) => (
                <li key={i} className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50/60 px-3 py-2">
                  <div className="flex min-w-0 items-center gap-2">
                    <FileText className="h-4 w-4 shrink-0 text-slate-400" />
                    <span className="truncate text-sm font-medium text-slate-700">{file.name}</span>
                    <span className="shrink-0 text-xs text-slate-400">({(file.size / 1024).toFixed(1)} KB)</span>
                  </div>
                  <button
                    onClick={() => removeFile(i)}
                    className="grid h-7 w-7 shrink-0 place-items-center rounded-lg text-slate-400 transition-colors hover:bg-rose-50 hover:text-rose-600"
                    aria-label={`Remove ${file.name}`}
                  >
                    <X className="h-4 w-4" />
                  </button>
                </li>
              ))}
            </ul>
          )}

          <div className="flex flex-wrap items-center gap-3">
            <button
              onClick={() => uploadAndProcess(files)}
              disabled={uploading || files.length === 0 || !activeCompany}
              className="btn-primary"
            >
              {uploading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Processing…
                </>
              ) : (
                `Upload & Process${files.length > 0 ? ` (${files.length})` : ''}`
              )}
            </button>
            <Link to="/transactions" className="text-sm font-semibold text-brand-600 hover:underline">
              View extracted transactions →
            </Link>
          </div>
        </div>
      </SectionCard>

      {/* Uploaded files table */}
      <div className="card-flush">
        <div className="flex flex-col gap-3 border-b border-slate-100 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="section-title">Uploaded Files</h2>
            <p className="section-subtitle mt-0.5">{uploadedFiles.length} file(s)</p>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                {['Filename', 'Type', 'Source', 'Bank / Account', 'Extracted Rows', 'Status', 'Actions'].map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {isLoading &&
                Array.from({ length: 3 }).map((_, i) => (
                  <tr key={i}>
                    {Array.from({ length: 7 }).map((__, j) => (
                      <td key={j}>
                        <div className="skeleton h-4 w-full max-w-[120px]" />
                      </td>
                    ))}
                  </tr>
                ))}

              {!isLoading && uploadedFiles.length === 0 && (
                <tr>
                  <td colSpan={7}>
                    <EmptyState
                      icon={FileText}
                      title="No files uploaded yet"
                      description="Drop a file above or try one of the sample bank statements."
                    />
                  </td>
                </tr>
              )}

              {uploadedFiles.map((f) => (
                <tr key={f.file_id}>
                  <td className="font-medium text-slate-800">{f.filename}</td>
                  <td className="text-slate-600">{f.file_type}</td>
                  <td className="text-slate-600">
                    {f.source_type === 'BANK_STATEMENT' ? 'Bank Statement' : 'Excel Accounting'}
                  </td>
                  <td className="text-slate-600">
                    {f.bank_ledger || f.bank_name || f.account_number ? (
                      <div>
                        <div className="font-medium text-slate-800">{f.bank_ledger || f.bank_name || '—'}</div>
                        {f.account_number && !(f.bank_ledger || '').includes(f.account_number) && (
                          <div className="text-xs text-slate-400">A/c {f.account_number}</div>
                        )}
                      </div>
                    ) : (
                      <span className="text-slate-300">—</span>
                    )}
                  </td>
                  <td className="tabular-nums font-medium text-slate-800">{f.transaction_count}</td>
                  <td>
                    <span
                      className={clsx('badge', {
                        'badge-green': f.status === 'PROCESSED',
                        'badge-yellow': f.status === 'UPLOADED' || f.status === 'PROCESSING' || f.status === 'PASSWORD_REQUIRED',
                        'badge-red': f.status === 'FAILED',
                      })}
                    >
                      {f.status === 'PROCESSED' && <CheckCircle2 className="h-3 w-3" />}
                      {f.status === 'FAILED' && <AlertCircle className="h-3 w-3" />}
                      {f.status === 'PROCESSING' && <Loader2 className="h-3 w-3 animate-spin" />}
                      {f.status === 'PASSWORD_REQUIRED' && <Lock className="h-3 w-3" />}
                      {f.status === 'PASSWORD_REQUIRED' ? 'Password required' : f.status}
                    </span>
                    {f.status === 'PROCESSING' && (
                      <div className="mt-1.5 w-32">
                        <div className="h-1 w-full overflow-hidden rounded-full bg-slate-100">
                          <div
                            className="h-full rounded-full bg-brand-500 transition-all"
                            style={{ width: `${Math.min(Math.max(f.progress ?? 0, 0), 100)}%` }}
                          />
                        </div>
                        {f.stage && <p className="mt-1 text-xs text-slate-400">{f.stage}</p>}
                      </div>
                    )}
                    {f.status === 'FAILED' && f.error_message && (
                      <p className="mt-1 max-w-[220px] text-xs text-rose-600">{f.error_message}</p>
                    )}
                  </td>
                  <td>
                    <div className="flex items-center gap-1">
                      {f.status === 'PASSWORD_REQUIRED' && (
                        <button
                          onClick={() => openPasswordPrompt(f)}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-brand-50 px-2.5 py-1.5 text-xs font-semibold text-brand-700 transition-colors hover:bg-brand-100"
                          title="Enter password to unlock"
                          aria-label={`Enter password for ${f.filename}`}
                        >
                          <KeyRound className="h-4 w-4" />
                          Unlock
                        </button>
                      )}
                      <button
                        onClick={() => handleReprocess(f)}
                        className="grid h-8 w-8 place-items-center rounded-lg text-slate-400 transition-colors hover:bg-brand-50 hover:text-brand-600"
                        title="Reprocess file"
                        aria-label={`Reprocess ${f.filename}`}
                      >
                        <RefreshCw className="h-4 w-4" />
                      </button>
                      <button
                        onClick={() => handleDelete(f.file_id)}
                        className="grid h-8 w-8 place-items-center rounded-lg text-slate-400 transition-colors hover:bg-rose-50 hover:text-rose-600"
                        title="Delete file"
                        aria-label={`Delete ${f.filename}`}
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <PasswordPrompt
        open={passwordQueue.length > 0}
        filename={passwordQueue[0]?.filename ?? ''}
        submitting={submittingPassword}
        error={passwordError}
        onSubmit={submitPassword}
        onCancel={cancelPassword}
      />
    </div>
  )
}
