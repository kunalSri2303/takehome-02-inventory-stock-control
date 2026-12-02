import { useCallback, useEffect, useState } from 'react'
import {
  AlertCircle,
  AlertTriangle,
  ArrowRightLeft,
  BarChart3,
  Boxes,
  Clock,
  Layers,
  Loader2,
  MapPin,
  RefreshCw,
} from 'lucide-react'
import { api } from '../api'

function KpiCard({ title, value, subtitle, icon: Icon, tone = 'indigo' }) {
  const toneClasses = {
    indigo: 'bg-indigo-50 text-indigo-600',
    emerald: 'bg-emerald-50 text-emerald-600',
    amber: 'bg-amber-50 text-amber-600',
    slate: 'bg-slate-100 text-slate-700',
  }
  return (
    <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-4 flex items-start justify-between gap-3">
      <div>
        <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">{title}</p>
        <p className="mt-1 text-2xl font-bold text-gray-900">{value}</p>
        {subtitle && <p className="mt-1 text-xs text-gray-500">{subtitle}</p>}
      </div>
      <div className={`p-2.5 rounded-lg shrink-0 ${toneClasses[tone] || toneClasses.indigo}`}>
        <Icon className="h-5 w-5" />
      </div>
    </div>
  )
}

export default function DashboardView({ currentUser }) {
  const isManager = currentUser.role === 'manager'

  const [overview, setOverview] = useState(null)
  const [recentData, setRecentData] = useState({ items: [], total: 0, page: 1, page_size: 10 })
  const [loading, setLoading] = useState(true)
  const [recentLoading, setRecentLoading] = useState(false)
  const [error, setError] = useState('')

  const [recentPage, setRecentPage] = useState(1)
  const [sortBy, setSortBy] = useState('created_at')
  const [sortOrder, setSortOrder] = useState('desc')

  const loadOverview = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await api.getDashboard(10)
      setOverview(data)
    } catch (err) {
      setError(err.message || 'Failed to load dashboard')
    } finally {
      setLoading(false)
    }
  }, [])

  const loadRecent = useCallback(async () => {
    setRecentLoading(true)
    try {
      const res = await api.getDashboardRecentMovements({
        page: recentPage,
        page_size: 10,
        sort_by: sortBy,
        sort_order: sortOrder,
      })
      setRecentData(res)
    } catch (err) {
      setError(err.message || 'Failed to load recent movements')
    } finally {
      setRecentLoading(false)
    }
  }, [recentPage, sortBy, sortOrder])

  useEffect(() => {
    loadOverview()
  }, [loadOverview])

  useEffect(() => {
    loadRecent()
  }, [loadRecent])

  const handleRefresh = async () => {
    await Promise.all([loadOverview(), loadRecent()])
  }

  if (loading && !overview) {
    return (
      <div className="py-16 flex flex-col items-center justify-center text-gray-500 gap-2">
        <Loader2 className="h-7 w-7 animate-spin text-indigo-600" />
        <span className="text-sm">Loading dashboard analytics…</span>
      </div>
    )
  }

  if (error && !overview) {
    return (
      <div className="bg-white rounded-lg border border-red-200 p-6 text-center space-y-3">
        <AlertCircle className="h-7 w-7 text-red-500 mx-auto" />
        <p className="text-sm text-red-700">{error}</p>
        <button
          type="button"
          onClick={handleRefresh}
          className="px-4 py-1.5 rounded-md bg-indigo-600 text-white text-sm font-medium"
        >
          Retry
        </button>
      </div>
    )
  }

  const kpis = overview?.kpis || {
    total_active_items: 0,
    total_active_locations: 0,
    total_stock_quantity: '0.00',
    items_below_reorder: 0,
    active_alert_count: 0,
    total_stock_movements: 0,
    movements_today: 0,
    movements_last_7_days: 0,
  }
  const categories = overview?.categories || []
  const locations = overview?.locations || []
  const weekly = overview?.weekly_activity || []

  const maxCategoryQty = Math.max(
    1,
    ...categories.map((c) => Number(c.total_quantity) || 0)
  )
  const maxWeeklyQty = Math.max(
    1,
    ...weekly.flatMap((w) => [
      Number(w.receipt_quantity) || 0,
      Number(w.issue_quantity) || 0,
      Number(w.transfer_quantity) || 0,
      Number(w.adjustment_quantity) || 0,
    ])
  )
  const totalRecentPages = Math.max(1, Math.ceil(recentData.total / recentData.page_size))

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-gray-900">Inventory Dashboard</h2>
          <p className="text-xs text-gray-500">
            {isManager
              ? 'Organization-wide stock analytics derived from the immutable ledger'
              : 'Stock analytics scoped to your assigned locations'}
          </p>
        </div>
        <button
          type="button"
          onClick={handleRefresh}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-gray-300 bg-white text-xs font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="flex items-start gap-2 rounded-md bg-red-50 border border-red-200 p-3 text-sm text-red-700">
          <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        <KpiCard
          title="Active Items"
          value={kpis.total_active_items}
          subtitle="Non-archived catalog SKUs"
          icon={Boxes}
          tone="indigo"
        />
        <KpiCard
          title={isManager ? 'Active Locations' : 'Assigned Locations'}
          value={kpis.total_active_locations}
          subtitle="Active stock-holding sites"
          icon={MapPin}
          tone="slate"
        />
        <KpiCard
          title="Total Stock On Hand"
          value={kpis.total_stock_quantity}
          subtitle="Derived from ledger movements"
          icon={Layers}
          tone="emerald"
        />
        <KpiCard
          title="Active Low-Stock Alerts"
          value={kpis.active_alert_count}
          subtitle="Undismissed item and location alerts"
          icon={AlertTriangle}
          tone={kpis.active_alert_count > 0 ? 'amber' : 'emerald'}
        />
        <KpiCard
          title="Total Stock Movements"
          value={kpis.total_stock_movements}
          subtitle="All accessible ledger entries"
          icon={ArrowRightLeft}
          tone="indigo"
        />
        <KpiCard
          title="Recent Stock Activity"
          value={`${kpis.movements_today} today`}
          subtitle={`${kpis.movements_last_7_days} movements in last 7 days`}
          icon={Clock}
          tone="slate"
        />
      </div>

      {/* Category & Location Summaries */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Category-wise Stock Summary */}
        <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-5">
          <h3 className="text-base font-semibold text-gray-900 mb-3">
            Category-wise Stock Summary
          </h3>
          {categories.length === 0 ? (
            <p className="text-sm text-gray-500 py-4">No categories available yet.</p>
          ) : (
            <div className="space-y-3">
              {categories.map((cat) => {
                const qty = Number(cat.total_quantity) || 0
                const pct = Math.max(0, Math.min(100, (qty / maxCategoryQty) * 100))
                return (
                  <div key={cat.category_id ?? 'uncategorized'} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-gray-800">
                        {cat.category_name}{' '}
                        <span className="text-gray-400 font-normal">
                          ({cat.item_count} {cat.item_count === 1 ? 'item' : 'items'})
                        </span>
                      </span>
                      <span className="font-semibold text-gray-900">{cat.total_quantity}</span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-gray-100 overflow-hidden">
                      <div
                        className="h-full rounded-full bg-indigo-500 transition-all"
                        style={{ width: `${qty > 0 ? Math.max(pct, 4) : 0}%` }}
                      />
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </div>

        {/* Location-wise Stock Summary */}
        <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-5">
          <h3 className="text-base font-semibold text-gray-900 mb-3">
            Location-wise Stock Summary
          </h3>
          {locations.length === 0 ? (
            <p className="text-sm text-gray-500 py-4">No accessible locations found.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-gray-200 text-xs">
                <thead className="bg-gray-50">
                  <tr>
                    <th className="px-3 py-2 text-left font-medium text-gray-600">Location</th>
                    <th className="px-3 py-2 text-right font-medium text-gray-600">Items</th>
                    <th className="px-3 py-2 text-right font-medium text-gray-600">Low Stock</th>
                    <th className="px-3 py-2 text-right font-medium text-gray-600">On Hand</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {locations.map((loc) => (
                    <tr key={loc.location_id}>
                      <td className="px-3 py-2">
                        <div className="font-medium text-gray-900">{loc.location_name}</div>
                        <div className="text-[11px] font-mono text-gray-500">
                          {loc.location_code}
                          {!loc.is_active ? ' · Inactive' : ''}
                        </div>
                      </td>
                      <td className="px-3 py-2 text-right text-gray-700">{loc.item_count}</td>
                      <td className="px-3 py-2 text-right">
                        <span
                          className={`inline-flex px-2 py-0.5 rounded-full font-medium ${
                            loc.low_stock_items_count > 0
                              ? 'bg-amber-100 text-amber-800'
                              : 'bg-gray-100 text-gray-600'
                          }`}
                        >
                          {loc.low_stock_items_count}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-right font-semibold text-gray-900">
                        {loc.total_quantity}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {/* Eight-Week Stock Activity Chart */}
      <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div className="flex items-center gap-2">
            <BarChart3 className="h-5 w-5 text-indigo-600" />
            <div>
              <h3 className="text-base font-semibold text-gray-900">
                8-Week Stock Activity
              </h3>
              <p className="text-xs text-gray-500">
                Weekly movement volume (UTC Monday–Sunday) across accessible locations
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs text-gray-600">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-emerald-500" /> Receipts
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-rose-500" /> Issues
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-indigo-500" /> Transfers
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-sm bg-amber-500" /> Adjustments
            </span>
          </div>
        </div>

        <div className="grid grid-cols-4 sm:grid-cols-8 gap-3 items-end pt-2">
          {weekly.map((w) => {
            const bars = [
              { key: 'R', label: 'Receipts', val: Number(w.receipt_quantity) || 0, color: 'bg-emerald-500' },
              { key: 'I', label: 'Issues', val: Number(w.issue_quantity) || 0, color: 'bg-rose-500' },
              { key: 'T', label: 'Transfers', val: Number(w.transfer_quantity) || 0, color: 'bg-indigo-500' },
              { key: 'A', label: 'Adjustments', val: Number(w.adjustment_quantity) || 0, color: 'bg-amber-500' },
            ]
            return (
              <div key={w.week_start} className="flex flex-col items-center">
                <div className="h-36 w-full flex items-end justify-center gap-1 border-b border-gray-200 pb-1">
                  {bars.map((b) => {
                    const heightPct = b.val > 0 ? Math.max(6, (b.val / maxWeeklyQty) * 100) : 0
                    return (
                      <div
                        key={b.key}
                        title={`${w.week_label} ${b.label}: ${b.val}`}
                        className={`w-2.5 sm:w-3 rounded-t ${b.color} transition-all`}
                        style={{ height: `${heightPct}%` }}
                      />
                    )
                  })}
                </div>
                <span className="mt-1.5 text-[11px] font-medium text-gray-700">{w.week_label}</span>
                <span className="text-[10px] text-gray-400">{w.movement_count} mov</span>
              </div>
            )
          })}
        </div>
      </div>

      {/* Recent Stock Activity */}
      <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h3 className="text-base font-semibold text-gray-900">
              Recent Stock Activity ({recentData.total})
            </h3>
            <p className="text-xs text-gray-500">Latest movements in accessible locations</p>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={sortBy}
              onChange={(e) => {
                setSortBy(e.target.value)
                setRecentPage(1)
              }}
              className="px-2.5 py-1.5 border border-gray-300 rounded-md text-xs bg-white"
            >
              <option value="created_at">Sort: Timestamp</option>
              <option value="quantity">Sort: Quantity</option>
              <option value="movement_type">Sort: Type</option>
            </select>
            <select
              value={sortOrder}
              onChange={(e) => {
                setSortOrder(e.target.value)
                setRecentPage(1)
              }}
              className="px-2.5 py-1.5 border border-gray-300 rounded-md text-xs bg-white"
            >
              <option value="desc">Descending</option>
              <option value="asc">Ascending</option>
            </select>
          </div>
        </div>

        {recentLoading ? (
          <div className="py-8 flex justify-center">
            <Loader2 className="h-5 w-5 animate-spin text-gray-500" />
          </div>
        ) : recentData.items.length === 0 ? (
          <p className="text-sm text-gray-500 py-6 text-center">No recent stock activity yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-gray-200 text-xs">
              <thead className="bg-gray-50">
                <tr>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">Timestamp</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">Item</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">Type</th>
                  <th className="px-3 py-2 text-right font-medium text-gray-600">Quantity</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">Location(s)</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">Recorded By</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {recentData.items.map((m) => (
                  <tr key={m.id}>
                    <td className="px-3 py-2 text-gray-600">
                      {new Date(m.created_at).toLocaleString()}
                    </td>
                    <td className="px-3 py-2">
                      <span className="font-mono text-gray-500">{m.item_sku}</span>{' '}
                      <span className="font-medium text-gray-900">{m.item_name}</span>
                    </td>
                    <td className="px-3 py-2 uppercase font-semibold text-indigo-700">
                      {m.movement_type}
                      {m.adjustment_direction ? ` (${m.adjustment_direction})` : ''}
                    </td>
                    <td className="px-3 py-2 text-right font-semibold text-gray-900">
                      {m.quantity} {m.unit_of_measure}
                    </td>
                    <td className="px-3 py-2 text-gray-700">
                      {m.movement_type === 'transfer'
                        ? `${m.source_location_name || `#${m.source_location_id}`} → ${
                            m.destination_location_name || `#${m.destination_location_id}`
                          }`
                        : m.location_name || `#${m.location_id}`}
                    </td>
                    <td className="px-3 py-2 text-gray-700">{m.user_name}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="mt-4 flex items-center justify-between text-xs text-gray-600">
          <span>
            Page {recentData.page} of {totalRecentPages}
          </span>
          <div className="space-x-2">
            <button
              type="button"
              disabled={recentPage <= 1}
              onClick={() => setRecentPage((p) => Math.max(1, p - 1))}
              className="px-2.5 py-1 rounded border border-gray-300 disabled:opacity-40"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={recentPage >= totalRecentPages}
              onClick={() => setRecentPage((p) => p + 1)}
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
