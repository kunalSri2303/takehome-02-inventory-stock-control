import { useCallback, useEffect, useState } from 'react'
import { Package, LogOut, Loader2, Boxes, ArrowRightLeft, MapPin, Activity, LayoutDashboard, Bell } from 'lucide-react'
import { api, getStoredToken, setStoredToken } from './api'
import LoginView from './components/LoginView'
import DashboardView from './components/DashboardView'
import ItemsView from './components/ItemsView'
import StockView from './components/StockView'
import LocationsStaffView from './components/LocationsStaffView'
import SystemStatusView from './components/SystemStatusView'
import AlertsView from './components/AlertsView'

const VALID_TABS = new Set(['dashboard', 'items', 'stock', 'alerts', 'locations', 'status'])

function getTabFromHash() {
  const hash = window.location.hash.replace(/^#\/?/, '')
  return VALID_TABS.has(hash) ? hash : 'dashboard'
}

export default function App() {
  const [health, setHealth] = useState(null)
  const [healthStatus, setHealthStatus] = useState('loading')
  const [currentUser, setCurrentUser] = useState(null)
  const [authLoading, setAuthLoading] = useState(true)
  const [activeTab, setActiveTab] = useState(getTabFromHash)
  const [alertCount, setAlertCount] = useState(null)

  const refreshAlertCount = useCallback(async () => {
    try {
      setAlertCount((await api.getAlertCount()).count)
    } catch {
      setAlertCount(null)
    }
  }, [])

  useEffect(() => {
    if (!currentUser) return undefined
    refreshAlertCount()
    const timer = window.setInterval(refreshAlertCount, 30000)
    window.addEventListener('inventory-alerts-changed', refreshAlertCount)
    return () => {
      window.clearInterval(timer)
      window.removeEventListener('inventory-alerts-changed', refreshAlertCount)
    }
  }, [currentUser, refreshAlertCount])

  const checkHealth = useCallback(async () => {
    setHealthStatus('loading')
    try {
      const data = await api.getHealth()
      setHealth(data)
      setHealthStatus(data.status === 'ok' ? 'ok' : 'error')
    } catch {
      setHealth(null)
      setHealthStatus('error')
    }
  }, [])

  useEffect(() => {
    checkHealth()
  }, [checkHealth])

  useEffect(() => {
    const token = getStoredToken()
    if (!token) {
      setAuthLoading(false)
      return
    }
    api
      .getMe()
      .then((user) => setCurrentUser(user))
      .catch(() => {
        setStoredToken(null)
        setCurrentUser(null)
      })
      .finally(() => setAuthLoading(false))
  }, [])

  useEffect(() => {
    const onHashChange = () => setActiveTab(getTabFromHash())
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  const selectTab = (tab) => {
    setActiveTab(tab)
    window.location.hash = `#/${tab}`
  }

  const handleLogout = () => {
    setStoredToken(null)
    setCurrentUser(null)
  }

  if (authLoading) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <Loader2 className="h-8 w-8 animate-spin text-indigo-600" />
      </div>
    )
  }

  if (!currentUser) {
    return (
      <LoginView
        health={health}
        healthStatus={healthStatus}
        onLoginSuccess={(user) => setCurrentUser(user)}
      />
    )
  }

  const navItems = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'items', label: 'Items', icon: Boxes },
    { id: 'stock', label: 'Stock Ledger', icon: ArrowRightLeft },
    { id: 'alerts', label: 'Low Stock', icon: Bell },
    { id: 'locations', label: 'Locations & Staff', icon: MapPin },
    { id: 'status', label: 'System Status', icon: Activity },
  ]

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col">
      <header className="bg-white border-b border-gray-200">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-3 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <Package className="h-7 w-7 text-indigo-600" />
            <div>
              <h1 className="text-lg font-bold text-gray-900">BUSY Inventory &amp; Stock Control</h1>
              <p className="text-xs text-gray-500">Inventory Catalog &amp; Append-Only Stock Ledger</p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="text-right">
              <p className="text-sm font-medium text-gray-900">{currentUser.full_name}</p>
              <p className="text-xs text-gray-500 uppercase">{currentUser.role}</p>
            </div>
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-gray-300 text-xs font-medium text-gray-700 hover:bg-gray-50"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign out
            </button>
          </div>
        </div>

        <nav className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 flex gap-1 overflow-x-auto">
          {navItems.map((tab) => {
            const Icon = tab.icon
            const isActive = activeTab === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => selectTab(tab.id)}
                className={`inline-flex items-center gap-1.5 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors ${
                  isActive
                    ? 'border-indigo-600 text-indigo-600'
                    : 'border-transparent text-gray-600 hover:text-gray-900'
                }`}
              >
                <Icon className="h-4 w-4" />
                {tab.label}
                {tab.id === 'alerts' && alertCount !== null && (
                  <span className="ml-1 rounded-full bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
                    {alertCount}
                  </span>
                )}
              </button>
            )
          })}
        </nav>
      </header>

      <main className="flex-1 max-w-6xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6">
        {activeTab === 'dashboard' && <DashboardView currentUser={currentUser} />}
        {activeTab === 'items' && <ItemsView currentUser={currentUser} />}
        {activeTab === 'stock' && <StockView currentUser={currentUser} />}
        {activeTab === 'alerts' && <AlertsView onAlertsChanged={refreshAlertCount} />}
        {activeTab === 'locations' && <LocationsStaffView currentUser={currentUser} />}
        {activeTab === 'status' && (
          <SystemStatusView health={health} status={healthStatus} onRefresh={checkHealth} />
        )}
      </main>

      <footer className="border-t border-gray-200 bg-white">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-3 text-center text-xs text-gray-400">
          BUSY Inventory &amp; Stock Control{health?.version ? ` · v${health.version}` : ''}
        </div>
      </footer>
    </div>
  )
}
