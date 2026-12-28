import { ChartNoAxesColumn, Cpu, History, ScanSearch, SlidersHorizontal } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { Link, NavLink, Outlet, ScrollRestoration, useLocation } from 'react-router'
import { SegmentedControl } from '../components/SegmentedControl'
import { ServerBanner } from '../components/ServerBanner'
import { useI18n } from '../i18n/context'

export function AppLayout() {
  const { t, locale, setLocale } = useI18n()
  const main = useMainFocus()

  const links = [
    { to: '/', label: t.nav.overview, icon: ChartNoAxesColumn },
    { to: '/history', label: t.nav.history, icon: History },
    { to: '/tolerances', label: t.nav.rules, icon: SlidersHorizontal },
    { to: '/model', label: t.nav.model, icon: Cpu },
  ]
  // On a phone, the main action sits in the middle, under the thumb.
  const tabs = [
    ...links.slice(0, 2),
    { to: '/inspect', label: t.nav.inspectShort, icon: ScanSearch },
    ...links.slice(2),
  ]

  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#content"
        className="button button-primary absolute top-2 left-2 z-50 not-focus:sr-only"
        onClick={(event) => {
          event.preventDefault()
          main.current?.focus()
        }}
      >
        {t.skip}
      </a>

      <header className="border-b border-line bg-panel">
        <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4 sm:px-6">
          <Link to="/" className="flex items-center gap-2.5 font-display text-lg font-semibold whitespace-nowrap">
            <img src="/favicon.svg" alt="" className="size-8" />
            {t.name}
          </Link>
          <nav aria-label={t.nav.label} className="hidden h-full gap-1 md:flex">
            {links.map(({ to, label }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className="flex items-center border-y-3 border-transparent px-3 font-medium whitespace-nowrap text-soft transition-colors hover:text-ink aria-[current=page]:border-b-blue aria-[current=page]:text-ink"
              >
                {label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <SegmentedControl
              label={t.language}
              value={locale}
              onChange={setLocale}
              options={[
                { value: 'fr', label: 'FR' },
                { value: 'en', label: 'EN' },
              ]}
            />
            <Link to="/inspect" className="button button-primary hidden lg:inline-flex">
              <ScanSearch aria-hidden className="size-5" />
              {t.nav.inspect}
            </Link>
          </div>
        </div>
      </header>

      <ServerBanner />

      <main
        id="content"
        ref={main}
        tabIndex={-1}
        className="mx-auto w-full max-w-6xl flex-1 px-4 pt-6 pb-28 sm:px-6 md:pt-10 md:pb-16"
      >
        <Outlet />
      </main>

      <nav
        aria-label={t.nav.label}
        className="fixed inset-x-0 bottom-0 z-40 border-t border-line bg-panel pb-[env(safe-area-inset-bottom)] md:hidden"
      >
        <ul className="grid grid-cols-5">
          {tabs.map(({ to, label, icon: Icon }) => (
            <li key={to}>
              <NavLink
                to={to}
                end={to === '/'}
                className="flex h-16 flex-col items-center justify-center gap-1 px-0.5 text-center text-xs font-medium text-soft aria-[current=page]:font-semibold aria-[current=page]:text-blue"
              >
                <span
                  className={`grid h-7 w-11 place-items-center rounded-sm ${to === '/inspect' ? 'bg-blue text-white' : ''}`}
                >
                  <Icon aria-hidden className="size-5.5" />
                </span>
                <span className="leading-none">{label}</span>
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <ScrollRestoration />
    </div>
  )
}

/** After a change of page, keyboard and screen reader users start from its content. */
function useMainFocus() {
  const main = useRef<HTMLElement>(null)
  const { pathname } = useLocation()
  const previous = useRef(pathname)
  useEffect(() => {
    if (previous.current === pathname) return
    previous.current = pathname
    main.current?.focus({ preventScroll: true })
  }, [pathname])
  return main
}
