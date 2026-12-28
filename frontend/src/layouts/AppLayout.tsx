import { NavLink, Outlet } from 'react-router'

interface NavItem {
  label: string
  to?: string
  /** Roadmap phase in which the page is delivered, shown while it does not exist yet. */
  plannedPhase?: number
}

const navItems: NavItem[] = [
  { label: 'Dashboard', to: '/' },
  { label: 'New inspection', plannedPhase: 6 },
  { label: 'Inspection history', plannedPhase: 6 },
  { label: 'Quality rules', plannedPhase: 6 },
  { label: 'About the AI model', plannedPhase: 6 },
]

function Brand() {
  return (
    <div className="flex items-center gap-2.5 px-2">
      <img src="/favicon.svg" alt="" className="size-7" />
      <div className="leading-tight">
        <p className="text-sm font-semibold text-white">Industrial Vision AI</p>
        <p className="text-xs text-slate-400">Visual quality inspection</p>
      </div>
    </div>
  )
}

function Navigation() {
  return (
    <nav aria-label="Main" className="flex gap-1 overflow-x-auto md:flex-col md:overflow-visible">
      {navItems.map((item) =>
        item.to ? (
          <NavLink
            key={item.label}
            to={item.to}
            end
            className={({ isActive }) =>
              `whitespace-nowrap rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                isActive ? 'bg-slate-800 text-white' : 'text-slate-300 hover:bg-slate-800/60 hover:text-white'
              }`
            }
          >
            {item.label}
          </NavLink>
        ) : (
          <span
            key={item.label}
            aria-disabled="true"
            title={`Available in phase ${item.plannedPhase}`}
            className="flex cursor-not-allowed items-center justify-between gap-3 whitespace-nowrap rounded-md px-3 py-2 text-sm text-slate-500"
          >
            {item.label}
            <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-slate-400">
              Soon
            </span>
          </span>
        ),
      )}
    </nav>
  )
}

export function AppLayout() {
  return (
    <div className="min-h-dvh md:flex">
      <aside className="flex flex-col gap-4 bg-slate-900 p-4 md:sticky md:top-0 md:h-dvh md:w-64 md:shrink-0 md:gap-8 md:py-6">
        <Brand />
        <Navigation />
      </aside>
      <main className="flex-1 px-4 py-6 md:px-10 md:py-10">
        <Outlet />
      </main>
    </div>
  )
}
