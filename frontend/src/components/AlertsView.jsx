import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, Loader2, RefreshCw } from 'lucide-react'
import { api } from '../api'

export default function AlertsView({ onAlertsChanged }) {
  const [alerts, setAlerts] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [dismissing, setDismissing] = useState('')

  const loadAlerts = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      setAlerts((await api.listAlerts()).alerts)
    } catch (err) {
      setError(err.message || 'Unable to load low-stock alerts.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { loadAlerts() }, [loadAlerts])

  const dismiss = async (alert) => {
    const key = `${alert.item_id}-${alert.location_id}`
    setDismissing(key)
    setError('')
    try {
      await api.dismissAlert(alert.item_id, alert.location_id)
      await loadAlerts()
      onAlertsChanged()
    } catch (err) {
      setError(err.message || 'Unable to dismiss alert.')
      await loadAlerts()
    } finally {
      setDismissing('')
    }
  }

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-gray-900">Low-stock alerts</h2>
          <p className="text-sm text-gray-500">Items at or below reorder level for each active location.</p>
        </div>
        <button type="button" onClick={loadAlerts} className="inline-flex items-center gap-2 rounded-md border border-gray-300 px-3 py-2 text-sm text-gray-700">
          <RefreshCw className="h-4 w-4" /> Refresh
        </button>
      </div>
      {error && <div role="alert" className="rounded-md bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}
      {loading ? (
        <div className="flex justify-center py-12"><Loader2 className="h-6 w-6 animate-spin text-indigo-600" aria-label="Loading alerts" /></div>
      ) : alerts.length === 0 ? (
        <div className="rounded-lg border border-gray-200 bg-white py-12 text-center text-sm text-gray-500">No active low-stock alerts.</div>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-gray-200 bg-white">
          <table className="min-w-full divide-y divide-gray-200 text-sm">
            <thead className="bg-gray-50"><tr>
              <th className="px-4 py-3 text-left font-medium text-gray-600">Item / SKU</th>
              <th className="px-4 py-3 text-left font-medium text-gray-600">Location</th>
              <th className="px-4 py-3 text-right font-medium text-gray-600">Available</th>
              <th className="px-4 py-3 text-right font-medium text-gray-600">Reorder level</th>
              <th className="px-4 py-3 text-left font-medium text-gray-600">Status</th>
              <th className="px-4 py-3" />
            </tr></thead>
            <tbody className="divide-y divide-gray-100">{alerts.map((alert) => {
              const key = `${alert.item_id}-${alert.location_id}`
              return <tr key={key}>
                <td className="px-4 py-3"><div className="font-medium text-gray-900">{alert.item_name}</div><div className="font-mono text-xs text-gray-500">{alert.sku}</div></td>
                <td className="px-4 py-3 text-gray-700">{alert.location_name} <span className="text-xs text-gray-400">({alert.location_code})</span></td>
                <td className="px-4 py-3 text-right font-semibold text-amber-700">{alert.quantity} {alert.unit_of_measure}</td>
                <td className="px-4 py-3 text-right text-gray-700">{alert.reorder_level}</td>
                <td className="px-4 py-3"><span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-1 text-xs font-medium text-amber-800"><AlertTriangle className="h-3 w-3" />{alert.status}</span></td>
                <td className="px-4 py-3 text-right"><button type="button" disabled={dismissing === key} onClick={() => dismiss(alert)} className="rounded-md border border-gray-300 px-3 py-1.5 text-xs font-medium text-gray-700 disabled:opacity-50">{dismissing === key ? 'Dismissing…' : 'Dismiss'}</button></td>
              </tr>
            })}</tbody>
          </table>
        </div>
      )}
    </section>
  )
}
