import { useState } from 'react'
import { AlertCircle, CheckCircle2, FileSpreadsheet, Loader2, Upload, X } from 'lucide-react'

export default function CsvImportPanel({
  title,
  columnsHint,
  onUpload,
  onSuccess,
  onClose,
}) {
  const [file, setFile] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState('')
  const [report, setReport] = useState(null)

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!file) {
      setError('Please select a CSV file first.')
      return
    }
    setUploading(true)
    setError('')
    setReport(null)
    try {
      const res = await onUpload(file)
      setReport(res)
      if ((res.imported_count > 0 || res.replayed_count > 0) && onSuccess) {
        await onSuccess()
      }
    } catch (err) {
      setError(err.message || 'CSV import failed')
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className="bg-white rounded-lg shadow-sm border border-indigo-200 p-5 space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2">
          <FileSpreadsheet className="h-5 w-5 text-indigo-600" />
          <div>
            <h3 className="text-base font-semibold text-gray-900">{title}</h3>
            <p className="text-xs text-gray-500">Expected columns: {columnsHint}</p>
          </div>
        </div>
        {onClose && (
          <button type="button" onClick={onClose} className="text-gray-400 hover:text-gray-600">
            <X className="h-5 w-5" />
          </button>
        )}
      </div>

      {error && (
        <div className="flex items-start gap-2 rounded-md bg-red-50 border border-red-200 p-3 text-xs text-red-700">
          <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} className="flex flex-wrap items-center gap-3">
        <input
          type="file"
          accept=".csv,text/csv"
          onChange={(e) => setFile(e.target.files?.[0] || null)}
          className="text-xs text-gray-700 file:mr-3 file:py-1.5 file:px-3 file:rounded-md file:border file:border-gray-300 file:text-xs file:font-medium file:bg-gray-50 hover:file:bg-gray-100"
        />
        <button
          type="submit"
          disabled={uploading || !file}
          className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-md bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-xs font-medium"
        >
          {uploading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Upload className="h-3.5 w-3.5" />}
          {uploading ? 'Importing…' : 'Upload & Import'}
        </button>
      </form>

      {report && (
        <div className="space-y-3 pt-2 border-t border-gray-100">
          <div className="flex flex-wrap items-center gap-3 text-xs">
            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-gray-100 text-gray-800 font-medium">
              Total rows: {report.total_rows}
            </span>
            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-green-100 text-green-800 font-medium">
              <CheckCircle2 className="h-3.5 w-3.5" /> Imported: {report.imported_count}
            </span>
            {report.replayed_count > 0 && (
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-blue-100 text-blue-800 font-medium">
                Replayed: {report.replayed_count}
              </span>
            )}
            <span
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full font-medium ${
                report.failed_count > 0
                  ? 'bg-red-100 text-red-800'
                  : 'bg-gray-100 text-gray-600'
              }`}
            >
              Failed: {report.failed_count}
            </span>
          </div>

          {report.results.length > 0 && (
            <div className="max-h-56 overflow-y-auto border border-gray-200 rounded-md">
              <table className="min-w-full divide-y divide-gray-200 text-xs">
                <thead className="bg-gray-50">
                  <tr>
                    <th className="px-3 py-1.5 text-left font-medium text-gray-600">Row</th>
                    <th className="px-3 py-1.5 text-left font-medium text-gray-600">Identifier</th>
                    <th className="px-3 py-1.5 text-left font-medium text-gray-600">Status</th>
                    <th className="px-3 py-1.5 text-left font-medium text-gray-600">Detail</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {report.results.map((r) => (
                    <tr key={`${r.row_number}-${r.identifier || ''}`}>
                      <td className="px-3 py-1.5 font-mono text-gray-500">{r.row_number}</td>
                      <td className="px-3 py-1.5 font-medium text-gray-800">{r.identifier || '-'}</td>
                      <td className="px-3 py-1.5">
                        <span
                          className={`uppercase font-semibold ${
                            r.status === 'error'
                              ? 'text-red-700'
                              : r.status === 'replayed'
                                ? 'text-blue-700'
                                : 'text-green-700'
                          }`}
                        >
                          {r.status}
                        </span>
                      </td>
                      <td className="px-3 py-1.5 text-gray-600">
                        {r.error ? r.error : `Record #${r.record_id}`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
