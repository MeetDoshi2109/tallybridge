import { useState, useCallback } from 'react'
import { useDropzone } from 'react-dropzone'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Upload, FileText, X, Trash2, Sparkles, CheckCircle2, AlertCircle, Loader2, RefreshCw } from 'lucide-react'
import { Link } from 'react-router-dom'
import toast from 'react-hot-toast'
import { clsx } from 'clsx'
import { filesService } from '../../services/files'
import { useAppStore } from '../../store/appStore'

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
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Import Documents</h1>
          <p className="text-sm text-slate-500">
            Upload bank statements or accounting Excel files to extract and classify transactions.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => handleLoadSample('hdfc')}
            disabled={uploading || !activeCompany}
            className="btn-secondary"
          >
            <Sparkles className="h-4 w-4 text-brand-600" />
            Try HDFC Sample
          </button>
          <button
            onClick={() => handleLoadSample('sbi')}
            disabled={uploading || !activeCompany}
            className="btn-secondary"
          >
            <Sparkles className="h-4 w-4 text-brand-600" />
            Try SBI Sample
          </button>
        </div>
      </div>

      {/* Upload card */}
      <div className="card space-y-5">
        <div>
          <p className="mb-2 text-sm font-medium text-slate-700">Document type</p>
          <div className="flex flex-wrap gap-2">
            {(['BANK_STATEMENT', 'EXCEL_ACCOUNTING'] as const).map((type) => (
              <button
                key={type}
                onClick={() => setSourceType(type)}
                className={clsx(
                  'rounded-lg border px-4 py-2 text-sm font-medium transition-colors',
                  sourceType === type
                    ? 'border-brand-500 bg-brand-50 text-brand-700'
                    : 'border-slate-300 text-slate-600 hover:bg-slate-50'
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
            'flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed p-10 transition-colors',
            isDragActive ? 'border-brand-400 bg-brand-50' : 'border-slate-300 bg-slate-50/50 hover:bg-slate-50'
          )}
        >
          <input {...getInputProps()} />
          <Upload className="mb-3 h-9 w-9 text-slate-400" />
          <p className="text-sm font-medium text-slate-700">
            {isDragActive ? 'Drop files here' : 'Drag & drop files here, or click to browse'}
          </p>
          <p className="mt-1 text-xs text-slate-400">Supports PDF, XLSX, XLS, CSV</p>
        </div>

        {files.length > 0 && (
          <div className="space-y-2">
            {files.map((file, i) => (
              <div key={i} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2">
                <div className="flex items-center gap-2">
                  <FileText className="h-4 w-4 text-slate-400" />
                  <span className="text-sm font-medium text-slate-700">{file.name}</span>
                  <span className="text-xs text-slate-400">({(file.size / 1024).toFixed(1)} KB)</span>
                </div>
                <button onClick={() => removeFile(i)} className="text-slate-400 hover:text-red-500">
                  <X className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        )}

        <div className="flex items-center gap-3">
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
          <Link to="/transactions" className="text-sm font-medium text-brand-600 hover:underline">
            View extracted transactions →
          </Link>
        </div>
      </div>

      {/* Uploaded files table */}
      <div className="card overflow-hidden p-0">
        <div className="border-b border-slate-200 px-6 py-4">
          <h2 className="text-base font-semibold text-slate-900">Uploaded Files</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b border-slate-200 bg-slate-50">
              <tr>
                {['Filename', 'Type', 'Source', 'Bank / Account', 'Extracted Rows', 'Status', 'Actions'].map((h) => (
                  <th key={h} className="px-4 py-3 text-left text-xs font-medium uppercase tracking-wide text-slate-500">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {isLoading && (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-400">Loading…</td>
                </tr>
              )}
              {!isLoading && uploadedFiles.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                    No files uploaded yet. Drop a file above or try one of the sample bank statements.
                  </td>
                </tr>
              )}
              {uploadedFiles.map((f) => (
                <tr key={f.file_id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-medium text-slate-800">{f.filename}</td>
                  <td className="px-4 py-3 text-slate-600">{f.file_type}</td>
                  <td className="px-4 py-3 text-slate-600">
                    {f.source_type === 'BANK_STATEMENT' ? 'Bank Statement' : 'Excel Accounting'}
                  </td>
                  <td className="px-4 py-3 text-slate-600">
                    {f.bank_name || f.account_number ? (
                      <div>
                        <div className="font-medium text-slate-800">{f.bank_name || '—'}</div>
                        {f.account_number && (
                          <div className="text-xs text-slate-400">A/c {f.account_number}</div>
                        )}
                      </div>
                    ) : (
                      <span className="text-slate-300">—</span>
                    )}
                  </td>
                  <td className="px-4 py-3 font-medium text-slate-800">{f.transaction_count}</td>
                  <td className="px-4 py-3">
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
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-1">
                      <button
                        onClick={() => handleReprocess(f.file_id, f.file_type)}
                        className="rounded p-1 text-slate-400 hover:bg-blue-50 hover:text-brand-600"
                        title="Reprocess file"
                      >
                        <RefreshCw className="h-4 w-4" />
                      </button>
                      <button
                        onClick={() => handleDelete(f.file_id)}
                        className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                        title="Delete file"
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
