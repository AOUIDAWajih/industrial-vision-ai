import type { ReactNode } from 'react'
import { useHealth } from '../hooks/useHealth'
import { API_URL } from '../services/apiClient'
import { StatusBadge } from './StatusBadge'

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4 py-2.5">
      <dt className="text-sm text-slate-500">{label}</dt>
      <dd className="text-right text-sm font-medium text-slate-900">{children}</dd>
    </div>
  )
}

export function SystemStatusCard() {
  const { data, error, isPending } = useHealth()

  let apiStatus: ReactNode
  if (isPending) apiStatus = <StatusBadge tone="neutral" label="Checking…" />
  else if (error) apiStatus = <StatusBadge tone="danger" label="Unreachable" />
  else apiStatus = <StatusBadge tone="success" label="Operational" />

  return (
    <section
      aria-labelledby="system-status-title"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
    >
      <h2 id="system-status-title" className="text-sm font-semibold text-slate-900">
        System status
      </h2>
      <dl className="mt-3 divide-y divide-slate-100">
        <Row label="Inspection API">{apiStatus}</Row>
        <Row label="API version">{data ? data.version : '—'}</Row>
        <Row label="Environment">{data ? data.environment : '—'}</Row>
        <Row label="AI model">
          <StatusBadge tone="neutral" label="Not integrated yet" />
        </Row>
      </dl>
      {error && (
        <p role="alert" className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">
          {error.message} Expected at <span className="font-mono">{API_URL || '(VITE_API_URL not set)'}</span>.
        </p>
      )}
    </section>
  )
}
