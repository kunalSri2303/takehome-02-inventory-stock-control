import { Package, Database, Server, CheckCircle, XCircle, Loader2, RefreshCw } from 'lucide-react'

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

export default function SystemStatusView({ health, status, onRefresh }) {
  return (
    <div className="space-y-6">
      <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-lg font-semibold text-gray-900">System Status</h2>
          <button
            type="button"
            onClick={onRefresh}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-gray-300 text-xs font-medium text-gray-700 hover:bg-gray-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="flex items-center gap-3 rounded-md border border-gray-100 bg-gray-50 p-4">
            <Package className="h-6 w-6 text-indigo-500" />
            <div>
              <p className="text-sm font-medium text-gray-700">Frontend</p>
              <StatusBadge status="ok" />
            </div>
          </div>
          <div className="flex items-center gap-3 rounded-md border border-gray-100 bg-gray-50 p-4">
            <Server className="h-6 w-6 text-indigo-500" />
            <div>
              <p className="text-sm font-medium text-gray-700">Backend API</p>
              <StatusBadge status={status} />
            </div>
          </div>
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

      {health && (
        <div className="bg-white rounded-lg shadow-sm border border-gray-200 p-6">
          <h3 className="text-base font-semibold text-gray-900 mb-3">Health Check Response</h3>
          <pre className="bg-gray-900 text-green-400 rounded-md p-4 text-sm overflow-x-auto">
            {JSON.stringify(health, null, 2)}
          </pre>
        </div>
      )}
    </div>
  )
}
