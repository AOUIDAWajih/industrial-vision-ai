import { SystemStatusCard } from '../components/SystemStatusCard'

export function DashboardPage() {
  return (
    <div className="mx-auto max-w-5xl">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Dashboard</h1>
        <p className="mt-1 text-sm text-slate-500">
          Automatic visual inspection of metal nuts. Anomaly detection prototype — not a certified
          metrology system.
        </p>
      </header>

      <div className="mt-8 grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-1">
          <SystemStatusCard />
        </div>
        <section
          aria-labelledby="inspections-title"
          className="rounded-xl border border-dashed border-slate-300 bg-white p-5 lg:col-span-2"
        >
          <h2 id="inspections-title" className="text-sm font-semibold text-slate-900">
            Inspections
          </h2>
          <p className="mt-3 text-sm text-slate-500">
            No inspections yet. Statistics will appear here once real inspections are recorded — this
            dashboard never shows placeholder figures.
          </p>
        </section>
      </div>
    </div>
  )
}
