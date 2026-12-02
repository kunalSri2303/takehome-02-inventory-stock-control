import { useCallback, useEffect, useState } from 'react'
import { ArrowRightLeft, AlertCircle, CheckCircle2, Download, Loader2, Upload } from 'lucide-react'
import { api } from '../api'
import CsvImportPanel from './CsvImportPanel'

function makeIdempotencyKey() {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) {
    return crypto.randomUUID()
  }
  return `mov-${Date.now()}-${Math.random().toString(36).slice(2)}`
}

export default function StockView({ currentUser }) {
  const isManager = currentUser.role === 'manager'

  const [items, setItems] = useState([])
  const [locations, setLocations] = useState([])
  const [summary, setSummary] = useState([])
  const [movementsData, setMovementsData] = useState({ items: [], total: 0, page: 1, page_size: 20 })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  // Filters for movements
  const [filterItemId, setFilterItemId] = useState('')
  const [filterLocationId, setFilterLocationId] = useState('')
  const [filterType, setFilterType] = useState('')
  const [page, setPage] = useState(1)

  // Movement form
  const [movementType, setMovementType] = useState('receipt')
  const [itemId, setItemId] = useState('')
  const [quantity, setQuantity] = useState('')
  const [locationId, setLocationId] = useState('')
  const [sourceLocationId, setSourceLocationId] = useState('')
  const [destinationLocationId, setDestinationLocationId] = useState('')
  const [adjustmentDirection, setAdjustmentDirection] = useState('increase')
  const [reason, setReason] = useState('')
  const [idempotencyKey, setIdempotencyKey] = useState(makeIdempotencyKey)
  const [submitting, setSubmitting] = useState(false)
  const [showImportReceipts, setShowImportReceipts] = useState(false)
  const [exporting, setExporting] = useState(false)

  const loadReferenceData = useCallback(async () => {
    try {
      const [itemsRes, locsRes, sumRes] = await Promise.all([
        api.listItems({ archived: false, page: 1, page_size: 100 }),
        api.listLocations(),
        api.getStockSummary(),
      ])
      setItems(itemsRes.items)
      setLocations(locsRes)
      setSummary(sumRes.positions)
      if (!itemId && itemsRes.items.length > 0) {
        setItemId(String(itemsRes.items[0].id))
      }
      if (!locationId && locsRes.length > 0) {
        setLocationId(String(locsRes[0].id))
        setSourceLocationId(String(locsRes[0].id))
        setDestinationLocationId(String((locsRes[1] || locsRes[0]).id))
      }
    } catch (err) {
      setError(err.message)
    }
  }, [itemId, locationId])

  const loadMovements = useCallback(async () => {
    setLoading(true)
    try {
      const res = await api.listMovements({
        item_id: filterItemId,
        location_id: filterLocationId,
        movement_type: filterType,
        page,
        page_size: 20,
      })
      setMovementsData(res)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [filterItemId, filterLocationId, filterType, page])

  useEffect(() => {
    loadReferenceData()
  }, [loadReferenceData])

  useEffect(() => {
    loadMovements()
  }, [loadMovements])

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setSuccess('')
    setSubmitting(true)
    try {
      const payload = {
        item_id: Number(itemId),
        movement_type: movementType,
        quantity: Number(quantity),
        reason: reason.trim() || null,
      }
      if (movementType === 'transfer') {
        payload.source_location_id = Number(sourceLocationId)
        payload.destination_location_id = Number(destinationLocationId)
      } else {
        payload.location_id = Number(locationId)
      }
      if (movementType === 'adjustment') {
        payload.adjustment_direction = adjustmentDirection
      }

      const created = await api.recordMovement(payload, idempotencyKey)
      setSuccess(`Recorded ${created.movement_type} (#${created.id}) for ${created.quantity} units`)
      setQuantity('')
      setReason('')
      setIdempotencyKey(makeIdempotencyKey())
      await Promise.all([loadReferenceData(), loadMovements()])
    } catch (err) {
      setError(err.message)
    } finally {
      setSubmitting(false)
    }
  }

  const handleExportCsv = async () => {
    setError('')
    setExporting(true)
    try {
      await api.exportStockCsv()
    } catch (err) {
      setError(err.message || 'Failed to export CSV')
    } finally {
      setExporting(false)
    }
  }

  const totalPages = Math.max(1, Math.ceil(movementsData.total / movementsData.page_size))

  return (
    <div className="space-y-6">
      {error && (
        <div className="flex items-start gap-2 rounded-md bg-red-50 border border-red-200 p-3 text-sm text-red-700">
          <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}
      {success && (
        <div className="flex items-start gap-2 rounded-md bg-green-50 border border-green-200 p-3 text-sm text-green-700">
          <CheckCircle2 className="h-4 w-4 mt-0.5 shrink-0" />
          <span>{success}</span>
        </div>
      )}

      {/* Record Movement Form */}
      <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div className="flex items-center gap-2">
            <ArrowRightLeft className="h-5 w-5 text-indigo-600" />
            <h2 className="text-lg font-semibold text-gray-900">Record Stock Movement</h2>
          </div>
          <button
            type="button"
            onClick={() => setShowImportReceipts((v) => !v)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-gray-300 bg-white hover:bg-gray-50 text-xs font-medium text-gray-700"
          >
            <Upload className="h-3.5 w-3.5" />
            Import Receipts CSV
          </button>
        </div>

        {showImportReceipts && (
          <div className="mb-5">
            <CsvImportPanel
              title="Bulk Import Stock Receipts (CSV)"
              columnsHint="sku, location_code, quantity, reason, idempotency_key"
              onUpload={(file) => api.importReceiptsCsv(file)}
              onSuccess={async () => {
                await Promise.all([loadReferenceData(), loadMovements()])
              }}
              onClose={() => setShowImportReceipts(false)}
            />
          </div>
        )}

        <form onSubmit={handleSubmit} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Movement Type</label>
            <select
              value={movementType}
              onChange={(e) => {
                setMovementType(e.target.value)
                setIdempotencyKey(makeIdempotencyKey())
              }}
              className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm bg-white"
            >
              <option value="receipt">Receipt (+)</option>
              <option value="issue">Issue (-)</option>
              <option value="transfer">Transfer (Source → Dest)</option>
              {isManager && <option value="adjustment">Adjustment (Manager)</option>}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Item</label>
            <select
              required
              value={itemId}
              onChange={(e) => {
                setItemId(e.target.value)
                setIdempotencyKey(makeIdempotencyKey())
              }}
              className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm bg-white"
            >
              {items.map((it) => (
                <option key={it.id} value={it.id}>
                  {it.sku} — {it.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Quantity (&gt; 0)</label>
            <input
              type="number"
              min="0.01"
              step="0.01"
              required
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              placeholder="0.00"
              className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm"
            />
          </div>

          {movementType === 'transfer' ? (
            <>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">
                  Source Location
                </label>
                <select
                  required
                  value={sourceLocationId}
                  onChange={(e) => setSourceLocationId(e.target.value)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm bg-white"
                >
                  {locations.map((loc) => (
                    <option key={loc.id} value={loc.id}>
                      {loc.name} ({loc.code})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">
                  Destination Location
                </label>
                <select
                  required
                  value={destinationLocationId}
                  onChange={(e) => setDestinationLocationId(e.target.value)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm bg-white"
                >
                  {locations.map((loc) => (
                    <option key={loc.id} value={loc.id}>
                      {loc.name} ({loc.code})
                    </option>
                  ))}
                </select>
              </div>
            </>
          ) : (
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Location</label>
              <select
                required
                value={locationId}
                onChange={(e) => setLocationId(e.target.value)}
                className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm bg-white"
              >
                {locations.map((loc) => (
                  <option key={loc.id} value={loc.id}>
                    {loc.name} ({loc.code})
                  </option>
                ))}
              </select>
            </div>
          )}

          {movementType === 'adjustment' && (
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">
                Adjustment Direction
              </label>
              <select
                value={adjustmentDirection}
                onChange={(e) => setAdjustmentDirection(e.target.value)}
                className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm bg-white"
              >
                <option value="increase">Increase (+)</option>
                <option value="decrease">Decrease (-)</option>
              </select>
            </div>
          )}

          <div className="sm:col-span-2">
            <label className="block text-xs font-medium text-gray-700 mb-1">
              Reason {movementType === 'adjustment' ? '(Required)' : '(Optional)'}
            </label>
            <input
              type="text"
              required={movementType === 'adjustment'}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g. Cycle count reconciliation or PO #1042"
              className="w-full px-3 py-2 border border-gray-300 rounded-md text-sm"
            />
          </div>

          <div className="flex items-end">
            <button
              type="submit"
              disabled={submitting || items.length === 0 || locations.length === 0}
              className="w-full flex justify-center items-center gap-2 px-4 py-2 rounded-md bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-medium"
            >
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
              {submitting ? 'Recording…' : 'Record Movement'}
            </button>
          </div>
        </form>
      </div>

      {/* Derived Stock Summary */}
      <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <h3 className="text-base font-semibold text-gray-900">
            Derived On-Hand Stock Positions
          </h3>
          <button
            type="button"
            onClick={handleExportCsv}
            disabled={exporting}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-gray-300 bg-white hover:bg-gray-50 disabled:opacity-50 text-xs font-medium text-gray-700"
          >
            {exporting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Download className="h-3.5 w-3.5" />}
            {exporting ? 'Exporting…' : 'Export Stock CSV'}
          </button>
        </div>
        {summary.length === 0 ? (
          <p className="text-sm text-gray-500">No stock movements recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-gray-200 text-sm">
              <thead className="bg-gray-50">
                <tr>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">SKU</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">Item</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">Location</th>
                  <th className="px-3 py-2 text-right font-medium text-gray-600">On Hand</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {summary.map((row) => (
                  <tr key={`${row.item_id}-${row.location_id}`}>
                    <td className="px-3 py-2 font-mono text-xs text-gray-700">{row.sku}</td>
                    <td className="px-3 py-2 font-medium text-gray-900">{row.name}</td>
                    <td className="px-3 py-2 text-gray-600">
                      {row.location_name} ({row.location_code})
                    </td>
                    <td className="px-3 py-2 text-right font-semibold text-gray-900">
                      {row.quantity} {row.unit_of_measure}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Immutable Ledger Table */}
      <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <h3 className="text-base font-semibold text-gray-900">
            Immutable Stock Ledger ({movementsData.total})
          </h3>
          <div className="flex flex-wrap gap-2">
            <select
              value={filterItemId}
              onChange={(e) => {
                setFilterItemId(e.target.value)
                setPage(1)
              }}
              className="px-2.5 py-1.5 border border-gray-300 rounded-md text-xs bg-white"
            >
              <option value="">All Items</option>
              {items.map((it) => (
                <option key={it.id} value={it.id}>
                  {it.sku}
                </option>
              ))}
            </select>
            <select
              value={filterLocationId}
              onChange={(e) => {
                setFilterLocationId(e.target.value)
                setPage(1)
              }}
              className="px-2.5 py-1.5 border border-gray-300 rounded-md text-xs bg-white"
            >
              <option value="">All Locations</option>
              {locations.map((loc) => (
                <option key={loc.id} value={loc.id}>
                  {loc.name}
                </option>
              ))}
            </select>
            <select
              value={filterType}
              onChange={(e) => {
                setFilterType(e.target.value)
                setPage(1)
              }}
              className="px-2.5 py-1.5 border border-gray-300 rounded-md text-xs bg-white"
            >
              <option value="">All Types</option>
              <option value="receipt">Receipt</option>
              <option value="issue">Issue</option>
              <option value="transfer">Transfer</option>
              <option value="adjustment">Adjustment</option>
            </select>
          </div>
        </div>

        {loading ? (
          <div className="py-10 flex justify-center">
            <Loader2 className="h-6 w-6 animate-spin text-gray-500" />
          </div>
        ) : movementsData.items.length === 0 ? (
          <p className="text-sm text-gray-500 py-6 text-center">No stock movements found.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-gray-200 text-xs">
              <thead className="bg-gray-50">
                <tr>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">ID</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">Timestamp</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">Item ID</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">Type</th>
                  <th className="px-3 py-2 text-right font-medium text-gray-600">Qty</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">Locations</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">Reason</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {movementsData.items.map((mov) => (
                  <tr key={mov.id}>
                    <td className="px-3 py-2 font-mono text-gray-500">#{mov.id}</td>
                    <td className="px-3 py-2 text-gray-600">
                      {new Date(mov.created_at).toLocaleString()}
                    </td>
                    <td className="px-3 py-2 font-medium text-gray-900">Item #{mov.item_id}</td>
                    <td className="px-3 py-2">
                      <span className="uppercase font-semibold text-indigo-700">
                        {mov.movement_type}
                        {mov.adjustment_direction ? ` (${mov.adjustment_direction})` : ''}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-right font-semibold">{mov.quantity}</td>
                    <td className="px-3 py-2 text-gray-700">
                      {mov.movement_type === 'transfer'
                        ? `Loc #${mov.source_location_id} → Loc #${mov.destination_location_id}`
                        : `Loc #${mov.location_id}`}
                    </td>
                    <td className="px-3 py-2 text-gray-600">{mov.reason || '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="mt-4 flex items-center justify-between text-xs text-gray-600">
          <span>
            Page {movementsData.page} of {totalPages}
          </span>
          <div className="space-x-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="px-2.5 py-1 rounded border border-gray-300 disabled:opacity-40"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
              className="px-2.5 py-1 rounded border border-gray-300 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
