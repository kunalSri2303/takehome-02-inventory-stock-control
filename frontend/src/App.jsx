import { useState, useEffect } from 'react'
import { Package, Database, Server, CheckCircle, XCircle, Loader2 } from 'lucide-react'

const API_BASE = 'http://localhost:8080'

function StatusBadge({ status }) {
  if (status === 'loading') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-yellow-100 px-2.5 py-0.5 text-xs font-medium text-yellow-800">
        <Loader2 className="h-3 w-3 animate-spin" />
        Checking…
      </span>
    )
  }
  if (status === 'ok') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-green-100 px-2.5 py-0.5 text-xs font-medium text-green-800">
        <CheckCircle className="h-3 w-3" />
        Connected
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-red-100 px-2.5 py-0.5 text-xs font-medium text-red-800">
      <XCircle className="h-3 w-3" />
      Unreachable
    </span>
  )
}

function App() {
  const [health, setHealth] = useState(null)
  const [status, setStatus] = useState('loading')

  useEffect(() => {
    fetch(`${API_BASE}/health`)
      .then((res) => res.json())
      .then((data) => {
        setHealth(data)
        setStatus(data.status === 'ok' ? 'ok' : 'error')
      })
      .catch(() => setStatus('error'))
  }, [])

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header */}
      <header className="bg-white border-b border-gray-200">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-4 flex items-center gap-3">
          <Package className="h-8 w-8 text-indigo-600" />
          <div>
            <h1 className="text-xl font-bold text-gray-900">
              BUSY Inventory &amp; Stock Control
            </h1>
            <p className="text-sm text-gray-500">Phase 1 — Project Foundation</p>
          </div>
        </div>
      </header>

      {/* Main content */}
      <main className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-10">
        {/* System status card */}
        <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6 mb-8">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">System Status</h2>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            {/* Frontend */}
            <div className="flex items-center gap-3 rounded-md border border-gray-100 bg-gray-50 p-4">
              <Package className="h-6 w-6 text-indigo-500" />
              <div>
                <p className="text-sm font-medium text-gray-700">Frontend</p>
                <StatusBadge status="ok" />
              </div>
            </div>
            {/* Backend API */}
            <div className="flex items-center gap-3 rounded-md border border-gray-100 bg-gray-50 p-4">
              <Server className="h-6 w-6 text-indigo-500" />
              <div>
                <p className="text-sm font-medium text-gray-700">Backend API</p>
                <StatusBadge status={status} />
              </div>
            </div>
            {/* Database */}
            <div className="flex items-center gap-3 rounded-md border border-gray-100 bg-gray-50 p-4">
              <Database className="h-6 w-6 text-indigo-500" />
              <div>
                <p className="text-sm font-medium text-gray-700">Database</p>
                <StatusBadge
                  status={
                    status === 'loading'
                      ? 'loading'
                      : health?.database === 'connected'
                        ? 'ok'
                        : 'error'
                  }
                />
              </div>
            </div>
          </div>
        </div>

        {/* Health response detail */}
        {health && (
          <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6 mb-8">
            <h2 className="text-lg font-semibold text-gray-900 mb-3">
              Health Check Response
            </h2>
            <pre className="bg-gray-900 text-green-400 rounded-md p-4 text-sm overflow-x-auto">
              {JSON.stringify(health, null, 2)}
            </pre>
          </div>
        )}

        {/* Phase overview */}
        <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
          <h2 className="text-lg font-semibold text-gray-900 mb-3">
            Phase 1 Checklist
          </h2>
          <ul className="space-y-2 text-sm text-gray-700">
            {[
              'React + Vite frontend with Tailwind CSS',
              'FastAPI backend with modular folder structure',
              'PostgreSQL database with SQLAlchemy ORM',
              'Alembic migrations for all initial tables',
              'Health-check endpoint with database connectivity test',
              'CORS configured for local development',
              'Environment variables — no hardcoded secrets',
            ].map((item) => (
              <li key={item} className="flex items-start gap-2">
                <CheckCircle className="h-4 w-4 mt-0.5 text-green-500 shrink-0" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>
      </main>

      {/* Footer */}
      <footer className="border-t border-gray-200 mt-12">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-4 text-center text-xs text-gray-400">
          BUSY Infotech — Take-home Assignment
          {health?.version && ` · v${health.version}`}
        </div>
      </footer>
    </div>
  )
}

export default App
