import { useState, useCallback } from 'react'
import { useDropzone } from 'react-dropzone'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Upload, FileText, X, Trash2, Sparkles, CheckCircle2, AlertCircle, Loader2, RefreshCw } from 'lucide-react'
import { Link } from 'react-router-dom'
import toast from 'react-hot-toast'
import { clsx } from 'clsx'
import { filesService } from '../../services/files'
import { useAppStore } from '../../store/appStore'
import { PageHeader, SectionCard, EmptyState } from '../../components/ui'

const ACCEPTED = {
  'application/pdf': ['.pdf'],
  'application/vnd.ms-excel': ['.xls'],
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
  'text/csv': ['.csv'],
}

export default function Import() {
  const { activeCompany } = useAppStore()
  const queryClient = useQueryClient()
  const [sourceType, setSourceType] = useState<'BANK_STATEMENT' | 'EXCEL_ACCOUNTING'>('BANK_STATEMENT')
  const [files, setFiles] = useState<File[]>([])
  const [uploading, setUploading] = useState(false)

  const { data: uploadedFiles = [], isLoading } = useQuery({
    queryKey: ['files', activeCompany?.id],
    queryFn: () => filesService.list(activeCompany?.id),
    refetchInterval: 4000,
  })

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
      for (const file of toUpload) {
        const res = await filesService.upload(activeCompany.id, file, sourceType)
        await filesService.process(res.file_id, { ocr_enabled: file.type === 'application/pdf' })
      }
      toast.success(`${toUpload.length} file(s) uploaded and queued for extraction.`)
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

  const handleReprocess = async (fileId: string, fileType: string) => {
    try {
      await filesService.process(fileId, { ocr_enabled: fileType === 'PDF' })
      toast.success('Re-extraction started')
      queryClient.invalidateQueries({ queryKey: ['files'] })
      queryClient.invalidateQueries({ queryKey: ['transactions'] })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Reprocess failed')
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
                    {f.bank_name || f.account_number ? (
                      <div>
                        <div className="font-medium text-slate-800">{f.bank_name || '—'}</div>
                        {f.account_number && <div className="text-xs text-slate-400">A/c {f.account_number}</div>}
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
                        'badge-yellow': f.status === 'UPLOADED' || f.status === 'PROCESSING',
                        'badge-red': f.status === 'FAILED',
                      })}
                    >
                      {f.status === 'PROCESSED' && <CheckCircle2 className="h-3 w-3" />}
                      {f.status === 'FAILED' && <AlertCircle className="h-3 w-3" />}
                      {f.status === 'PROCESSING' && <Loader2 className="h-3 w-3 animate-spin" />}
                      {f.status}
                    </span>
                  </td>
                  <td>
                    <div className="flex items-center gap-1">
                      <button
                        onClick={() => handleReprocess(f.file_id, f.file_type)}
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
    </div>
  )
}
