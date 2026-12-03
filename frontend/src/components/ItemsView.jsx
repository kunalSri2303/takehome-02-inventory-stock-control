import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Search,
  Plus,
  Archive,
  RotateCcw,
  Edit3,
  History,
  Loader2,
  AlertCircle,
  Upload,
  X,
} from 'lucide-react'
import { api } from '../api'
import CsvImportPanel from './CsvImportPanel'

export default function ItemsView({ currentUser }) {
  const isManager = currentUser.role === 'manager'

  const [itemsData, setItemsData] = useState({ items: [], total: 0, page: 1, page_size: 20 })
  const [categories, setCategories] = useState([])
  const [locations, setLocations] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const itemsRequestId = useRef(0)

  // Filters & sorting
  const [search, setSearch] = useState('')
  const [categoryId, setCategoryId] = useState('')
  const [locationId, setLocationId] = useState('')
  const [archivedFilter, setArchivedFilter] = useState('false')
  const [belowReorder, setBelowReorder] = useState('')
  const [sort, setSort] = useState('name')
  const [page, setPage] = useState(1)

  // Modals / forms
  const [showItemForm, setShowItemForm] = useState(false)
  const [showImportCsv, setShowImportCsv] = useState(false)
  const [editingItem, setEditingItem] = useState(null)
  const [itemForm, setItemForm] = useState({
    sku: '',
    name: '',
    description: '',
    unit_of_measure: 'units',
    reorder_level: '0',
    category_id: '',
  })
  const [savingItem, setSavingItem] = useState(false)

  const [newCategoryName, setNewCategoryName] = useState('')
  const [categoryError, setCategoryError] = useState('')

  // Detail modal (stock + timeline + notes)
  const [selectedItem, setSelectedItem] = useState(null)
  const [itemStock, setItemStock] = useState(null)
  const [timeline, setTimeline] = useState([])
  const [detailLoading, setDetailLoading] = useState(false)
  const [noteText, setNoteText] = useState('')
  const [noteSaving, setNoteSaving] = useState(false)

  const loadMetadata = useCallback(async () => {
    try {
      const [cats, locs] = await Promise.all([api.listCategories(), api.listLocations()])
      setCategories(cats)
      setLocations(locs)
    } catch (err) {
      setError(err.message)
    }
  }, [])

  const loadItems = useCallback(async () => {
    const requestId = ++itemsRequestId.current
    setLoading(true)
    setError('')
    try {
      const params = {
        page,
        page_size: 20,
        sort,
      }
      if (search.trim()) params.search = search.trim()
      if (categoryId) params.category_id = categoryId
      if (locationId) params.location_id = locationId
      if (archivedFilter !== 'all') params.archived = archivedFilter
      if (belowReorder !== '') params.below_reorder = belowReorder

      const res = await api.listItems(params)
      if (requestId === itemsRequestId.current) setItemsData(res)
    } catch (err) {
      if (requestId === itemsRequestId.current) setError(err.message)
    } finally {
      if (requestId === itemsRequestId.current) setLoading(false)
    }
  }, [page, sort, search, categoryId, locationId, archivedFilter, belowReorder])

  useEffect(() => {
    loadMetadata()
  }, [loadMetadata])

  useEffect(() => {
    loadItems()
  }, [loadItems])

  const openCreateItem = () => {
    setEditingItem(null)
    setItemForm({
      sku: '',
      name: '',
      description: '',
      unit_of_measure: 'units',
      reorder_level: '0',
      category_id: categories[0]?.id ? String(categories[0].id) : '',
    })
    setShowItemForm(true)
  }

  const openEditItem = (item) => {
    setEditingItem(item)
    setItemForm({
      sku: item.sku,
      name: item.name,
      description: item.description || '',
      unit_of_measure: item.unit_of_measure,
      reorder_level: String(item.reorder_level),
      category_id: String(item.category_id),
    })
    setShowItemForm(true)
  }

  const handleSaveItem = async (e) => {
    e.preventDefault()
    setSavingItem(true)
    setError('')
    try {
      const payload = {
        sku: itemForm.sku,
        name: itemForm.name,
        description: itemForm.description || null,
        unit_of_measure: itemForm.unit_of_measure,
        reorder_level: Number(itemForm.reorder_level),
        category_id: Number(itemForm.category_id),
      }
      if (editingItem) {
        await api.updateItem(editingItem.id, payload)
      } else {
        await api.createItem(payload)
      }
      setShowItemForm(false)
      await loadItems()
    } catch (err) {
      setError(err.message)
    } finally {
      setSavingItem(false)
    }
  }

  const handleArchiveToggle = async (item) => {
    setError('')
    try {
      if (item.is_archived) {
        await api.restoreItem(item.id)
      } else {
        await api.archiveItem(item.id)
      }
      await loadItems()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleCreateCategory = async (e) => {
    e.preventDefault()
    if (!newCategoryName.trim()) return
    setCategoryError('')
    try {
      await api.createCategory({ name: newCategoryName.trim() })
      setNewCategoryName('')
      await loadMetadata()
    } catch (err) {
      setCategoryError(err.message)
    }
  }

  const openItemDetail = async (item) => {
    setSelectedItem(item)
    setDetailLoading(true)
    setItemStock(null)
    setTimeline([])
    try {
      const [stockRes, timelineRes] = await Promise.all([
        api.getItemStock(item.id),
        api.getItemTimeline(item.id),
      ])
      setItemStock(stockRes)
      setTimeline(timelineRes)
    } catch (err) {
      setError(err.message)
    } finally {
      setDetailLoading(false)
    }
  }

  const handleAddNote = async (e) => {
    e.preventDefault()
    if (!noteText.trim() || !selectedItem) return
    setNoteSaving(true)
    try {
      await api.addItemNote(selectedItem.id, noteText.trim())
      setNoteText('')
      const timelineRes = await api.getItemTimeline(selectedItem.id)
      setTimeline(timelineRes)
    } catch (err) {
      setError(err.message)
    } finally {
      setNoteSaving(false)
    }
  }

  const totalPages = Math.max(1, Math.ceil(itemsData.total / itemsData.page_size))

  return (
    <div className="space-y-6">
      {error && (
        <div className="flex items-start gap-2 rounded-md bg-red-50 border border-red-200 p-3 text-sm text-red-700">
          <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {isManager && (
        <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm font-medium text-gray-700">Categories:</span>
              {categories.map((cat) => (
                <span
                  key={cat.id}
                  className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-gray-100 text-gray-800"
                >
                  {cat.name}
                </span>
              ))}
            </div>
            <form onSubmit={handleCreateCategory} className="flex items-center gap-2">
              <input
                type="text"
                value={newCategoryName}
                onChange={(e) => setNewCategoryName(e.target.value)}
                placeholder="New category name"
                className="px-2.5 py-1.5 border border-gray-300 rounded-md text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
              <button
                type="submit"
                className="px-3 py-1.5 rounded-md bg-gray-800 hover:bg-gray-900 text-white text-xs font-medium"
              >
                Add Category
              </button>
            </form>
          </div>
          {categoryError && <p className="mt-2 text-xs text-red-600">{categoryError}</p>}
        </div>
      )}

      <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="text-lg font-semibold text-gray-900">Items Catalog</h2>
            <p className="text-xs text-gray-500">{itemsData.total} matching item(s)</p>
          </div>
          {isManager && (
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setShowImportCsv((v) => !v)}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-md border border-gray-300 bg-white hover:bg-gray-50 text-gray-700 text-sm font-medium"
              >
                <Upload className="h-4 w-4" />
                Import CSV
              </button>
              <button
                type="button"
                onClick={openCreateItem}
                disabled={categories.length === 0}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-md bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-medium"
              >
                <Plus className="h-4 w-4" />
                New Item
              </button>
            </div>
          )}
        </div>

        {isManager && showImportCsv && (
          <div className="mb-5">
            <CsvImportPanel
              title="Bulk Import Items (CSV)"
              columnsHint="sku, name, category, unit_of_measure, reorder_level, description"
              onUpload={(file) => api.importItemsCsv(file)}
              onSuccess={loadItems}
              onClose={() => setShowImportCsv(false)}
            />
          </div>
        )}

        {/* Filter bar */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 mb-4">
          <div className="relative lg:col-span-2">
            <Search className="h-4 w-4 text-gray-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                setPage(1)
              }}
              placeholder="Search name or SKU…"
              className="w-full pl-9 pr-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          <select
            value={categoryId}
            onChange={(e) => {
              setCategoryId(e.target.value)
              setPage(1)
            }}
            className="px-3 py-2 border border-gray-300 rounded-md text-sm bg-white"
          >
            <option value="">All Categories</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>

          <select
            value={locationId}
            onChange={(e) => {
              setLocationId(e.target.value)
              setPage(1)
            }}
            className="px-3 py-2 border border-gray-300 rounded-md text-sm bg-white"
          >
            <option value="">All Accessible Locations</option>
            {locations.map((loc) => (
              <option key={loc.id} value={loc.id}>
                {loc.name}
              </option>
            ))}
          </select>

          <select
            value={archivedFilter}
            onChange={(e) => {
              setArchivedFilter(e.target.value)
              setPage(1)
            }}
            className="px-3 py-2 border border-gray-300 rounded-md text-sm bg-white"
          >
            <option value="false">Active Only</option>
            <option value="true">Archived Only</option>
            <option value="all">All Statuses</option>
          </select>

          <select
            value={sort}
            onChange={(e) => setSort(e.target.value)}
            className="px-3 py-2 border border-gray-300 rounded-md text-sm bg-white"
          >
            <option value="name">Sort: Name</option>
            <option value="sku">Sort: SKU</option>
            <option value="on_hand">Sort: On-Hand Qty</option>
            <option value="reorder_level">Sort: Reorder Level</option>
          </select>
        </div>

        <div className="mb-4 flex items-center gap-2">
          <label className="inline-flex items-center gap-2 text-xs text-gray-700 cursor-pointer">
            <input
              type="checkbox"
              checked={belowReorder === 'true'}
              onChange={(e) => {
                setBelowReorder(e.target.checked ? 'true' : '')
                setPage(1)
              }}
              className="rounded border-gray-300 text-indigo-600"
            />
            Show only items at or below reorder level
          </label>
        </div>

        {loading ? (
          <div className="py-12 flex justify-center text-gray-500">
            <Loader2 className="h-6 w-6 animate-spin" />
          </div>
        ) : itemsData.items.length === 0 ? (
          <div className="py-10 text-center text-sm text-gray-500">No items match your filters.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-gray-200 text-sm">
              <thead className="bg-gray-50">
                <tr>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">SKU</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">Name</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">Category</th>
                  <th className="px-3 py-2 text-right font-medium text-gray-600">On Hand</th>
                  <th className="px-3 py-2 text-right font-medium text-gray-600">Reorder</th>
                  <th className="px-3 py-2 text-left font-medium text-gray-600">Status</th>
                  <th className="px-3 py-2 text-right font-medium text-gray-600">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {itemsData.items.map((item) => {
                  const isLow = Number(item.on_hand_quantity) <= Number(item.reorder_level)
                  return (
                    <tr key={item.id} className="hover:bg-gray-50">
                      <td className="px-3 py-2.5 font-mono text-xs text-gray-700">{item.sku}</td>
                      <td className="px-3 py-2.5 font-medium text-gray-900">{item.name}</td>
                      <td className="px-3 py-2.5 text-gray-600">{item.category_name || '-'}</td>
                      <td className="px-3 py-2.5 text-right font-medium">
                        <span className={isLow ? 'text-amber-700' : 'text-gray-900'}>
                          {item.on_hand_quantity} {item.unit_of_measure}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 text-right text-gray-600">{item.reorder_level}</td>
                      <td className="px-3 py-2.5">
                        {item.is_archived ? (
                          <span className="inline-flex px-2 py-0.5 rounded-full text-xs bg-gray-200 text-gray-700">
                            Archived
                          </span>
                        ) : (
                          <span className="inline-flex px-2 py-0.5 rounded-full text-xs bg-green-100 text-green-800">
                            Active
                          </span>
                        )}
                      </td>
                      <td className="px-3 py-2.5 text-right space-x-2">
                        <button
                          type="button"
                          onClick={() => openItemDetail(item)}
                          className="inline-flex items-center gap-1 text-xs text-indigo-600 hover:text-indigo-800 font-medium"
                        >
                          <History className="h-3.5 w-3.5" /> Details
                        </button>
                        {isManager && (
                          <>
                            <button
                              type="button"
                              onClick={() => openEditItem(item)}
                              className="inline-flex items-center gap-1 text-xs text-gray-700 hover:text-gray-900 font-medium"
                            >
                              <Edit3 className="h-3.5 w-3.5" /> Edit
                            </button>
                            <button
                              type="button"
                              onClick={() => handleArchiveToggle(item)}
                              className="inline-flex items-center gap-1 text-xs text-amber-700 hover:text-amber-900 font-medium"
                            >
                              {item.is_archived ? (
                                <>
                                  <RotateCcw className="h-3.5 w-3.5" /> Restore
                                </>
                              ) : (
                                <>
                                  <Archive className="h-3.5 w-3.5" /> Archive
                                </>
                              )}
                            </button>
                          </>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}

        <div className="mt-4 flex items-center justify-between text-xs text-gray-600">
          <span>
            Page {itemsData.page} of {totalPages}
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

      {/* Create/Edit Item Modal */}
      {showItemForm && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-lg shadow-lg max-w-md w-full p-6">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-base font-semibold text-gray-900">
                {editingItem ? 'Edit Item' : 'Create Item'}
              </h3>
              <button type="button" onClick={() => setShowItemForm(false)}>
                <X className="h-5 w-5 text-gray-400" />
              </button>
            </div>
            <form onSubmit={handleSaveItem} className="space-y-3">
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">SKU</label>
                <input
                  required
                  value={itemForm.sku}
                  onChange={(e) => setItemForm({ ...itemForm, sku: e.target.value })}
                  className="w-full px-3 py-1.5 border border-gray-300 rounded-md text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Name</label>
                <input
                  required
                  value={itemForm.name}
                  onChange={(e) => setItemForm({ ...itemForm, name: e.target.value })}
                  className="w-full px-3 py-1.5 border border-gray-300 rounded-md text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Category</label>
                <select
                  required
                  value={itemForm.category_id}
                  onChange={(e) => setItemForm({ ...itemForm, category_id: e.target.value })}
                  className="w-full px-3 py-1.5 border border-gray-300 rounded-md text-sm bg-white"
                >
                  {categories.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Unit</label>
                  <input
                    required
                    value={itemForm.unit_of_measure}
                    onChange={(e) => setItemForm({ ...itemForm, unit_of_measure: e.target.value })}
                    className="w-full px-3 py-1.5 border border-gray-300 rounded-md text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Reorder Level</label>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    required
                    value={itemForm.reorder_level}
                    onChange={(e) => setItemForm({ ...itemForm, reorder_level: e.target.value })}
                    className="w-full px-3 py-1.5 border border-gray-300 rounded-md text-sm"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Description</label>
                <textarea
                  rows={2}
                  value={itemForm.description}
                  onChange={(e) => setItemForm({ ...itemForm, description: e.target.value })}
                  className="w-full px-3 py-1.5 border border-gray-300 rounded-md text-sm"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowItemForm(false)}
                  className="px-3 py-1.5 rounded-md border border-gray-300 text-sm text-gray-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={savingItem}
                  className="px-4 py-1.5 rounded-md bg-indigo-600 text-white text-sm font-medium disabled:opacity-50"
                >
                  {savingItem ? 'Saving…' : 'Save'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Item Detail + Stock + Immutable Timeline Modal */}
      {selectedItem && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center p-4 z-50">
          <div className="bg-white rounded-lg shadow-lg max-w-2xl w-full max-h-[85vh] flex flex-col">
            <div className="px-6 py-4 border-b border-gray-200 flex items-center justify-between">
              <div>
                <h3 className="text-base font-semibold text-gray-900">
                  {selectedItem.name} ({selectedItem.sku})
                </h3>
                <p className="text-xs text-gray-500">Derived Stock &amp; Immutable History</p>
              </div>
              <button type="button" onClick={() => setSelectedItem(null)}>
                <X className="h-5 w-5 text-gray-400" />
              </button>
            </div>

            <div className="p-6 overflow-y-auto space-y-6">
              {detailLoading ? (
                <div className="py-8 flex justify-center">
                  <Loader2 className="h-6 w-6 animate-spin text-gray-500" />
                </div>
              ) : (
                <>
                  {itemStock && (
                    <div>
                      <h4 className="text-sm font-semibold text-gray-800 mb-2">
                        Stock by Accessible Location (Total: {itemStock.total_quantity}{' '}
                        {itemStock.unit_of_measure})
                      </h4>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        {itemStock.locations.map((loc) => (
                          <div
                            key={loc.location_id}
                            className="flex items-center justify-between px-3 py-2 rounded border border-gray-200 bg-gray-50 text-xs"
                          >
                            <span className="font-medium text-gray-700">
                              {loc.location_name} ({loc.location_code})
                            </span>
                            <span className="font-semibold text-gray-900">{loc.quantity}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  <div>
                    <h4 className="text-sm font-semibold text-gray-800 mb-2">Timeline &amp; Notes</h4>
                    <form onSubmit={handleAddNote} className="flex gap-2 mb-4">
                      <input
                        type="text"
                        value={noteText}
                        onChange={(e) => setNoteText(e.target.value)}
                        placeholder="Add an immutable note…"
                        className="flex-1 px-3 py-1.5 border border-gray-300 rounded-md text-sm"
                      />
                      <button
                        type="submit"
                        disabled={noteSaving || !noteText.trim()}
                        className="px-3 py-1.5 rounded-md bg-indigo-600 text-white text-xs font-medium disabled:opacity-50"
                      >
                        {noteSaving ? 'Adding…' : 'Add Note'}
                      </button>
                    </form>

                    {timeline.length === 0 ? (
                      <p className="text-xs text-gray-500">No timeline events yet.</p>
                    ) : (
                      <ul className="space-y-2">
                        {timeline.map((entry) => (
                          <li
                            key={`${entry.entry_type}-${entry.id}`}
                            className="p-3 rounded-md border border-gray-200 text-xs bg-white"
                          >
                            <div className="flex justify-between text-gray-500 mb-1">
                              <span className="font-medium text-gray-700">
                                {entry.actor_name || `User #${entry.actor_id}`} · {entry.action}
                              </span>
                              <span>{new Date(entry.created_at).toLocaleString()}</span>
                            </div>
                            {entry.entry_type === 'note' ? (
                              <p className="text-gray-800">{entry.note}</p>
                            ) : entry.field_name ? (
                              <p className="text-gray-700">
                                Changed <span className="font-mono">{entry.field_name}</span> from{' '}
                                <span className="line-through text-red-600">
                                  {entry.old_value ?? 'null'}
                                </span>{' '}
                                to <span className="text-green-700">{entry.new_value ?? 'null'}</span>
                              </p>
                            ) : (
                              <p className="text-gray-700">{entry.new_value}</p>
                            )}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
