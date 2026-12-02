const API_ORIGIN = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')
const API_V1 = `${API_ORIGIN}/api/v1`
const TOKEN_KEY = 'busy_inventory_token'

export function getStoredToken() {
  return localStorage.getItem(TOKEN_KEY)
}

export function setStoredToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token)
  } else {
    localStorage.removeItem(TOKEN_KEY)
  }
}

function formatApiError(data, fallbackMessage) {
  if (!data) return fallbackMessage
  if (typeof data.detail === 'string') return data.detail
  if (Array.isArray(data.detail)) {
    return data.detail
      .map((err) => {
        const loc = Array.isArray(err.loc) ? err.loc.slice(1).join('.') : ''
        return loc ? `${loc}: ${err.msg}` : err.msg
      })
      .join('; ')
  }
  return fallbackMessage
}

async function request(path, options = {}, { useRoot = false } = {}) {
  const base = useRoot ? API_ORIGIN : API_V1
  const url = `${base}${path}`
  const token = getStoredToken()

  const headers = new Headers(options.headers || {})
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`)
  }
  if (
    options.body &&
    !(options.body instanceof URLSearchParams) &&
    !(options.body instanceof FormData) &&
    !headers.has('Content-Type')
  ) {
    headers.set('Content-Type', 'application/json')
  }

  const res = await fetch(url, {
    ...options,
    headers,
  })

  if (res.status === 204) {
    return null
  }

  let data = null
  const contentType = res.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    data = await res.json()
  }

  if (!res.ok) {
    if (res.status === 401) {
      setStoredToken(null)
    }
    const err = new Error(formatApiError(data, `Request failed (${res.status})`))
    err.status = res.status
    err.data = data
    throw err
  }

  return data
}

export const api = {
  getHealth: () => request('/health', {}, { useRoot: true }),

  login: async (email, password) => {
    const body = new URLSearchParams({
      username: email.trim(),
      password,
    })
    const data = await request('/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body,
    })
    setStoredToken(data.access_token)
    return data
  },

  getMe: () => request('/auth/me'),

  // Categories
  listCategories: () => request('/categories'),
  createCategory: (payload) =>
    request('/categories', { method: 'POST', body: JSON.stringify(payload) }),
  updateCategory: (id, payload) =>
    request(`/categories/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteCategory: (id) =>
    request(`/categories/${id}`, { method: 'DELETE' }),

  // Locations
  listLocations: () => request('/locations'),
  createLocation: (payload) =>
    request('/locations', { method: 'POST', body: JSON.stringify(payload) }),
  updateLocation: (id, payload) =>
    request(`/locations/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),

  // Items & Timeline
  listItems: (params = {}) => {
    const qs = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') {
        qs.set(k, String(v))
      }
    })
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request(`/items${suffix}`)
  },
  getItem: (id) => request(`/items/${id}`),
  createItem: (payload) =>
    request('/items', { method: 'POST', body: JSON.stringify(payload) }),
  updateItem: (id, payload) =>
    request(`/items/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  archiveItem: (id) =>
    request(`/items/${id}/archive`, { method: 'POST' }),
  restoreItem: (id) =>
    request(`/items/${id}/restore`, { method: 'POST' }),
  importItemsCsv: (file) => {
    const formData = new FormData()
    formData.append('file', file)
    return request('/items/import', { method: 'POST', body: formData })
  },
  getItemTimeline: (id) => request(`/items/${id}/timeline`),
  addItemNote: (id, note) =>
    request(`/items/${id}/notes`, {
      method: 'POST',
      body: JSON.stringify({ note }),
    }),

  // Stock Ledger & Positions
  getDashboard: (recentLimit = 10) =>
    request(`/dashboard?recent_limit=${encodeURIComponent(recentLimit)}`),
  getAlertCount: () => request('/alerts/count'),
  listAlerts: () => request('/alerts'),
  dismissAlert: async (itemId, locationId) => {
    const response = await request(`/alerts/${itemId}/${locationId}/dismiss`, { method: 'POST' })
    window.dispatchEvent(new Event('inventory-alerts-changed'))
    return response
  },
  getDashboardRecentMovements: (params = {}) => {
    const qs = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') {
        qs.set(k, String(v))
      }
    })
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request(`/dashboard/recent-movements${suffix}`)
  },
  recordMovement: async (payload, idempotencyKey) => {
    const response = await request('/stock/movements', {
      method: 'POST',
      headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : {},
      body: JSON.stringify(payload),
    })
    window.dispatchEvent(new Event('inventory-alerts-changed'))
    return response
  },
  listMovements: (params = {}) => {
    const qs = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') {
        qs.set(k, String(v))
      }
    })
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    return request(`/stock/movements${suffix}`)
  },
  getItemStock: (itemId) => request(`/stock/items/${itemId}`),
  getLocationStock: (locationId) => request(`/stock/locations/${locationId}`),
  getStockSummary: () => request('/stock/summary'),
  importReceiptsCsv: (file) => {
    const formData = new FormData()
    formData.append('file', file)
    return request('/stock/import-receipts', { method: 'POST', body: formData }).then((result) => {
      window.dispatchEvent(new Event('inventory-alerts-changed'))
      return result
    })
  },
  exportStockCsv: async (params = {}) => {
    const qs = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') {
        qs.set(k, String(v))
      }
    })
    const suffix = qs.toString() ? `?${qs.toString()}` : ''
    const url = `${API_V1}/stock/export${suffix}`
    const token = getStoredToken()
    const res = await fetch(url, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
    if (!res.ok) {
      let data = null
      try {
        data = await res.json()
      } catch {
        data = null
      }
      throw new Error(formatApiError(data, `Export failed (${res.status})`))
    }
    const blob = await res.blob()
    const blobUrl = window.URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = blobUrl
    link.download = 'stock-positions.csv'
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.URL.revokeObjectURL(blobUrl)
  },

  // Admin (Manager only)
  listUsers: () => request('/admin/users'),
  createStaff: (payload) =>
    request('/admin/staff', { method: 'POST', body: JSON.stringify(payload) }),
  updateUserStatus: (userId, isActive) =>
    request(`/admin/users/${userId}`, {
      method: 'PATCH',
      body: JSON.stringify({ is_active: isActive }),
    }),
  listAssignments: () => request('/admin/assignments'),
  createAssignment: (staffId, locationId) =>
    request('/admin/assignments', {
      method: 'POST',
      body: JSON.stringify({ staff_id: Number(staffId), location_id: Number(locationId) }),
    }),
  deleteAssignment: (assignmentId) =>
    request(`/admin/assignments/${assignmentId}`, { method: 'DELETE' }),
}
