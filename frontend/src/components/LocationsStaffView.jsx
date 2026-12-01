import { useCallback, useEffect, useState } from 'react'
import { MapPin, Users, Trash2, AlertCircle, Loader2 } from 'lucide-react'
import { api } from '../api'

export default function LocationsStaffView({ currentUser }) {
  const isManager = currentUser.role === 'manager'

  const [locations, setLocations] = useState([])
  const [users, setUsers] = useState([])
  const [assignments, setAssignments] = useState([])
  const [selectedLocStock, setSelectedLocStock] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  // Forms (Manager only)
  const [locForm, setLocForm] = useState({ name: '', code: '', description: '' })
  const [staffForm, setStaffForm] = useState({ email: '', full_name: '', password: '' })
  const [assignForm, setAssignForm] = useState({ staff_id: '', location_id: '' })

  const loadAll = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const locs = await api.listLocations()
      setLocations(locs)
      if (isManager) {
        const [usersRes, assignRes] = await Promise.all([
          api.listUsers(),
          api.listAssignments(),
        ])
        setUsers(usersRes)
        setAssignments(assignRes)
        const staffList = usersRes.filter((u) => u.role === 'staff')
        if (!assignForm.staff_id && staffList.length > 0) {
          setAssignForm((prev) => ({ ...prev, staff_id: String(staffList[0].id) }))
        }
        if (!assignForm.location_id && locs.length > 0) {
          setAssignForm((prev) => ({ ...prev, location_id: String(locs[0].id) }))
        }
      }
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [isManager, assignForm.staff_id, assignForm.location_id])

  useEffect(() => {
    loadAll()
  }, [loadAll])

  const handleCreateLocation = async (e) => {
    e.preventDefault()
    setError('')
    try {
      await api.createLocation(locForm)
      setLocForm({ name: '', code: '', description: '' })
      await loadAll()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleCreateStaff = async (e) => {
    e.preventDefault()
    setError('')
    try {
      await api.createStaff(staffForm)
      setStaffForm({ email: '', full_name: '', password: '' })
      await loadAll()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleCreateAssignment = async (e) => {
    e.preventDefault()
    setError('')
    try {
      await api.createAssignment(assignForm.staff_id, assignForm.location_id)
      await loadAll()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleDeleteAssignment = async (id) => {
    setError('')
    try {
      await api.deleteAssignment(id)
      await loadAll()
    } catch (err) {
      setError(err.message)
    }
  }

  const handleInspectLocation = async (locId) => {
    setError('')
    try {
      const data = await api.getLocationStock(locId)
      setSelectedLocStock(data)
    } catch (err) {
      setError(err.message)
    }
  }

  const staffUsers = users.filter((u) => u.role === 'staff')

  if (loading) {
    return (
      <div className="py-12 flex justify-center">
        <Loader2 className="h-6 w-6 animate-spin text-gray-500" />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {error && (
        <div className="flex items-start gap-2 rounded-md bg-red-50 border border-red-200 p-3 text-sm text-red-700">
          <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Locations */}
      <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6 space-y-4">
        <div className="flex items-center gap-2">
          <MapPin className="h-5 w-5 text-indigo-600" />
          <h2 className="text-lg font-semibold text-gray-900">
            {isManager ? 'Locations' : 'Assigned Locations'}
          </h2>
        </div>

        {isManager && (
          <form onSubmit={handleCreateLocation} className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            <input
              required
              value={locForm.name}
              onChange={(e) => setLocForm({ ...locForm, name: e.target.value })}
              placeholder="Location name"
              className="px-3 py-1.5 border border-gray-300 rounded-md text-sm"
            />
            <input
              required
              value={locForm.code}
              onChange={(e) => setLocForm({ ...locForm, code: e.target.value })}
              placeholder="Code (e.g. WH-MAIN)"
              className="px-3 py-1.5 border border-gray-300 rounded-md text-sm"
            />
            <input
              value={locForm.description}
              onChange={(e) => setLocForm({ ...locForm, description: e.target.value })}
              placeholder="Description (optional)"
              className="px-3 py-1.5 border border-gray-300 rounded-md text-sm"
            />
            <button
              type="submit"
              className="px-4 py-1.5 rounded-md bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700"
            >
              Add Location
            </button>
          </form>
        )}

        {locations.length === 0 ? (
          <p className="text-sm text-gray-500">No accessible locations found.</p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {locations.map((loc) => (
              <div
                key={loc.id}
                className="p-4 rounded-md border border-gray-200 flex items-center justify-between"
              >
                <div>
                  <p className="font-medium text-gray-900 text-sm">{loc.name}</p>
                  <p className="text-xs font-mono text-gray-500">{loc.code}</p>
                </div>
                <button
                  type="button"
                  onClick={() => handleInspectLocation(loc.id)}
                  className="text-xs text-indigo-600 hover:text-indigo-800 font-medium"
                >
                  View Stock
                </button>
              </div>
            ))}
          </div>
        )}

        {selectedLocStock && (
          <div className="pt-4 border-t border-gray-200">
            <h3 className="text-sm font-semibold text-gray-800 mb-2">
              Stock at {selectedLocStock.location_name} ({selectedLocStock.location_code})
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              {selectedLocStock.items.map((it) => (
                <div
                  key={it.item_id}
                  className="flex justify-between px-3 py-2 rounded bg-gray-50 border border-gray-200 text-xs"
                >
                  <span>
                    {it.sku} — {it.name}
                  </span>
                  <span className="font-semibold">
                    {it.quantity} {it.unit_of_measure}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Staff & Location Assignments (Manager only) */}
      {isManager && (
        <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6 space-y-6">
          <div className="flex items-center gap-2">
            <Users className="h-5 w-5 text-indigo-600" />
            <h2 className="text-lg font-semibold text-gray-900">
              Staff Accounts &amp; Location Assignments
            </h2>
          </div>

          <form onSubmit={handleCreateStaff} className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            <input
              type="email"
              required
              value={staffForm.email}
              onChange={(e) => setStaffForm({ ...staffForm, email: e.target.value })}
              placeholder="Staff email"
              className="px-3 py-1.5 border border-gray-300 rounded-md text-sm"
            />
            <input
              required
              value={staffForm.full_name}
              onChange={(e) => setStaffForm({ ...staffForm, full_name: e.target.value })}
              placeholder="Full name"
              className="px-3 py-1.5 border border-gray-300 rounded-md text-sm"
            />
            <input
              type="password"
              required
              minLength={6}
              value={staffForm.password}
              onChange={(e) => setStaffForm({ ...staffForm, password: e.target.value })}
              placeholder="Password (min 6 chars)"
              className="px-3 py-1.5 border border-gray-300 rounded-md text-sm"
            />
            <button
              type="submit"
              className="px-4 py-1.5 rounded-md bg-gray-800 text-white text-sm font-medium hover:bg-gray-900"
            >
              Create Staff
            </button>
          </form>

          <form onSubmit={handleCreateAssignment} className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <select
              required
              value={assignForm.staff_id}
              onChange={(e) => setAssignForm({ ...assignForm, staff_id: e.target.value })}
              className="px-3 py-1.5 border border-gray-300 rounded-md text-sm bg-white"
            >
              <option value="">Select Staff Member</option>
              {staffUsers.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.full_name} ({u.email})
                </option>
              ))}
            </select>
            <select
              required
              value={assignForm.location_id}
              onChange={(e) => setAssignForm({ ...assignForm, location_id: e.target.value })}
              className="px-3 py-1.5 border border-gray-300 rounded-md text-sm bg-white"
            >
              <option value="">Select Location</option>
              {locations.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.name} ({l.code})
                </option>
              ))}
            </select>
            <button
              type="submit"
              className="px-4 py-1.5 rounded-md bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700"
            >
              Assign Staff to Location
            </button>
          </form>

          {assignments.length > 0 && (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-gray-200 text-xs">
                <thead className="bg-gray-50">
                  <tr>
                    <th className="px-3 py-2 text-left font-medium text-gray-600">Staff</th>
                    <th className="px-3 py-2 text-left font-medium text-gray-600">Location</th>
                    <th className="px-3 py-2 text-right font-medium text-gray-600">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {assignments.map((a) => {
                    const u = users.find((x) => x.id === a.user_id)
                    const loc = locations.find((x) => x.id === a.location_id)
                    return (
                      <tr key={a.id}>
                        <td className="px-3 py-2">
                          {u ? `${u.full_name} (${u.email})` : `User #${a.user_id}`}
                        </td>
                        <td className="px-3 py-2">
                          {loc ? `${loc.name} (${loc.code})` : `Location #${a.location_id}`}
                        </td>
                        <td className="px-3 py-2 text-right">
                          <button
                            type="button"
                            onClick={() => handleDeleteAssignment(a.id)}
                            className="inline-flex items-center gap-1 text-red-600 hover:text-red-800"
                          >
                            <Trash2 className="h-3.5 w-3.5" /> Remove
                          </button>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
