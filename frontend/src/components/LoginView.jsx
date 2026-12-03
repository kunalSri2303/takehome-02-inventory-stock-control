import { useState } from 'react'
import { Package, Lock, Mail, AlertCircle, Loader2, CheckCircle, XCircle, KeyRound } from 'lucide-react'
import { api } from '../api'

// Public demo accounts created by backend/scripts/seed_demo_data.py.
// Shown so reviewers can sign in without asking; set VITE_SHOW_DEMO_ACCOUNTS=false to hide.
const DEMO_ACCOUNTS = [
  { role: 'Manager', email: 'manager@example.com', password: 'DemoManager#2026', scope: 'All locations' },
  { role: 'Staff', email: 'staff@example.com', password: 'DemoStaff#2026', scope: 'Main Warehouse, Retail North' },
  { role: 'Staff', email: 'staff.south@example.com', password: 'DemoStaff#2026', scope: 'Retail South' },
]
const SHOW_DEMO_ACCOUNTS = import.meta.env.VITE_SHOW_DEMO_ACCOUNTS !== 'false'

export default function LoginView({ health, healthStatus, onLoginSuccess }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      await api.login(email, password)
      const me = await api.getMe()
      onLoginSuccess(me)
    } catch (err) {
      setError(err.message || 'Sign in failed')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col justify-center py-12 px-4 sm:px-6 lg:px-8">
      <div className="sm:mx-auto sm:w-full sm:max-w-md text-center">
        <div className="inline-flex items-center justify-center h-12 w-12 rounded-xl bg-indigo-600 text-white mb-4">
          <Package className="h-7 w-7" />
        </div>
        <h1 className="text-2xl font-bold text-gray-900">BUSY Inventory &amp; Stock Control</h1>
        <p className="mt-1 text-sm text-gray-500">Sign in to access inventory and stock ledger controls</p>
      </div>

      <div className="mt-8 sm:mx-auto sm:w-full sm:max-w-md">
        <div className="bg-white py-8 px-6 shadow-sm rounded-lg border border-gray-200">
          {error && (
            <div className="mb-4 flex items-start gap-2 rounded-md bg-red-50 border border-red-200 p-3 text-sm text-red-700">
              <AlertCircle className="h-4 w-4 mt-0.5 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1" htmlFor="login-email">
                Email address
              </label>
              <div className="relative">
                <Mail className="h-4 w-4 text-gray-400 absolute left-3 top-2.5" />
                <input
                  id="login-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full pl-9 pr-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  placeholder="manager@example.com"
                />
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1" htmlFor="login-password">
                Password
              </label>
              <div className="relative">
                <Lock className="h-4 w-4 text-gray-400 absolute left-3 top-2.5" />
                <input
                  id="login-password"
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full pl-9 pr-3 py-2 border border-gray-300 rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  placeholder="••••••••"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full flex justify-center items-center gap-2 py-2 px-4 rounded-md bg-indigo-600 hover:bg-indigo-700 disabled:opacity-60 text-white text-sm font-medium transition-colors"
            >
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
              {submitting ? 'Signing in…' : 'Sign in'}
            </button>
          </form>

          {SHOW_DEMO_ACCOUNTS && (
            <div className="mt-6 rounded-md border border-indigo-100 bg-indigo-50 p-3">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-indigo-900 mb-2">
                <KeyRound className="h-3.5 w-3.5" /> Demo accounts — click one to fill the form
              </div>
              <ul className="space-y-1.5">
                {DEMO_ACCOUNTS.map((acct) => (
                  <li key={acct.email}>
                    <button
                      type="button"
                      onClick={() => {
                        setEmail(acct.email)
                        setPassword(acct.password)
                        setError('')
                      }}
                      className="w-full text-left rounded px-2 py-1.5 bg-white border border-indigo-100 hover:border-indigo-300 text-xs"
                    >
                      <span className="font-semibold text-gray-900">{acct.role}</span>
                      <span className="text-gray-500"> · {acct.scope}</span>
                      <span className="block font-mono text-gray-700">
                        {acct.email} / {acct.password}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="mt-6 pt-4 border-t border-gray-100 flex items-center justify-between text-xs text-gray-500">
            <span>API &amp; Database Status</span>
            {healthStatus === 'loading' ? (
              <span className="inline-flex items-center gap-1 text-yellow-700">
                <Loader2 className="h-3.5 w-3.5 animate-spin" /> Checking…
              </span>
            ) : healthStatus === 'ok' && health?.database === 'connected' ? (
              <span className="inline-flex items-center gap-1 text-green-700 font-medium">
                <CheckCircle className="h-3.5 w-3.5" /> Connected
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 text-red-700 font-medium">
                <XCircle className="h-3.5 w-3.5" /> Unavailable
              </span>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
