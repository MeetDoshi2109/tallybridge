import { useState, useCallback } from 'react'
import { useDropzone } from 'react-dropzone'
import { Upload, FileText, X } from 'lucide-react'
import toast from 'react-hot-toast'
import { filesService } from '../../services/files'
import { useAppStore } from '../../store/appStore'
import { clsx } from 'clsx'

const ACCEPTED = {
  'application/pdf':                                         ['.pdf'],
  'application/vnd.ms-excel':                               ['.xls'],
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
  'text/csv':                                               ['.csv'],
}

export default function Import() {
  const { activeCompany } = useAppStore()
  const [sourceType, setSourceType] = useState<'BANK_STATEMENT' | 'EXCEL_ACCOUNTING'>('BANK_STATEMENT')
  const [files, setFiles] = useState<File[]>([])
  const [uploading, setUploading] = useState(false)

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

  const handleUpload = async () => {
    if (!activeCompany) {
      toast.error('No company selected. Configure a company in Settings first.')
      return
    }
    if (files.length === 0) {
      toast.error('Add at least one file.')
      return
    }

    setUploading(true)
    try {
      for (const file of files) {
        const { data } = await filesService.upload(activeCompany.id, file, sourceType)
        await filesService.process(data.file_id, { ocr_enabled: file.type === 'application/pdf' })
      }
      toast.success(`${files.length} file(s) queued for processing.`)
      setFiles([])
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Upload failed.')
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className="max-w-2xl space-y-6">
      <h1 className="text-2xl font-semibold text-gray-900">Import Documents</h1>

      {/* Source type */}
      <div className="card space-y-3">
        <p className="text-sm font-medium text-gray-700">Document type</p>
        <div className="flex gap-3">
          {(['BANK_STATEMENT', 'EXCEL_ACCOUNTING'] as const).map((type) => (
            <button
              key={type}
              onClick={() => setSourceType(type)}
              className={clsx(
                'rounded-lg border px-4 py-2 text-sm font-medium transition-colors',
                sourceType === type
                  ? 'border-brand-500 bg-brand-50 text-brand-700'
                  : 'border-gray-300 text-gray-600 hover:bg-gray-50'
              )}
            >
              {type === 'BANK_STATEMENT' ? 'Bank Statement' : 'Excel Accounting'}
            </button>
          ))}
        </div>
      </div>

      {/* Dropzone */}
      <div
        {...getRootProps()}
        className={clsx(
          'flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed p-10 transition-colors',
          isDragActive ? 'border-brand-400 bg-brand-50' : 'border-gray-300 bg-white hover:bg-gray-50'
        )}
      >
        <input {...getInputProps()} />
        <Upload className="mb-3 h-8 w-8 text-gray-400" />
        <p className="text-sm font-medium text-gray-700">
          {isDragActive ? 'Drop files here' : 'Drag & drop or click to select'}
        </p>
        <p className="mt-1 text-xs text-gray-400">PDF, XLSX, XLS, CSV supported</p>
      </div>

      {/* File list */}
      {files.length > 0 && (
        <div className="card space-y-2">
          {files.map((file, i) => (
            <div key={i} className="flex items-center justify-between rounded-lg bg-gray-50 px-3 py-2">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-gray-400" />
                <span className="text-sm text-gray-700">{file.name}</span>
                <span className="text-xs text-gray-400">({(file.size / 1024).toFixed(1)} KB)</span>
              </div>
              <button onClick={() => removeFile(i)}>
                <X className="h-4 w-4 text-gray-400 hover:text-red-500" />
              </button>
            </div>
          ))}
        </div>
      )}

      <button
        onClick={handleUpload}
        disabled={uploading || files.length === 0}
        className="btn-primary disabled:opacity-50"
      >
        {uploading ? 'Uploading…' : `Upload ${files.length > 0 ? `${files.length} file(s)` : ''}`}
      </button>
    </div>
  )
}
