import { ChevronLeft, ChevronRight, Search, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ErrorNote } from '../components/ErrorNote'
import { InspectionRow } from '../components/InspectionRow'
import { Skeleton } from '../components/Skeleton'
import { useHistory } from '../hooks/queries'
import { useTitle } from '../hooks/useTitle'
import { useI18n } from '../i18n/context'
import { STATUS_STYLES } from '../lib/status'
import { HISTORY_PAGE_SIZE, type HistoryFilters } from '../services/api'
import { type Status, STATUSES } from '../types/api'

/** Filters live in the address: a filtered list can be bookmarked and survives "back". */
function readFilters(params: URLSearchParams): HistoryFilters {
  const day = (name: string) => {
    const value = params.get(name) ?? ''
    return /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : ''
  }
  return {
    statuses: STATUSES.filter((status) => params.getAll('status').includes(status)),
    search: params.get('q') ?? '',
    from: day('from'),
    to: day('to'),
    page: Math.max(1, Math.trunc(Number(params.get('page'))) || 1),
  }
}

export function HistoryPage() {
  const { t, format } = useI18n()
  useTitle(t.history.title)
  const [params, setParams] = useSearchParams()
  const filters = readFilters(params)
  const { data, error, refetch, isPlaceholderData } = useHistory(filters)
  const filtered = filters.statuses.length > 0 || Boolean(filters.search || filters.from || filters.to)

  const change = (next: Partial<HistoryFilters>) => {
    const merged = { ...filters, page: 1, ...next }
    const query = new URLSearchParams()
    for (const status of merged.statuses) query.append('status', status)
    if (merged.search) query.set('q', merged.search)
    if (merged.from) query.set('from', merged.from)
    if (merged.to) query.set('to', merged.to)
    if (merged.page > 1) query.set('page', String(merged.page))
    setParams(query, { replace: next.page === undefined, preventScrollReset: next.page === undefined })
  }

  const toggle = (status: Status) =>
    change({
      statuses: filters.statuses.includes(status)
        ? filters.statuses.filter((item) => item !== status)
        : [...filters.statuses, status],
    })

  if (data?.total === 0 && !filtered && !isPlaceholderData) {
    return (
      <div className="max-w-prose">
        <h1 className="text-4xl">{t.history.empty}</h1>
        <p className="mt-3">{t.history.emptyNote}</p>
        <Link to="/inspect" className="button button-primary mt-6">
          {t.nav.inspect}
        </Link>
      </div>
    )
  }

  const pages = data ? Math.max(1, Math.ceil(data.total / HISTORY_PAGE_SIZE)) : 1
  const first = (filters.page - 1) * HISTORY_PAGE_SIZE + 1

  return (
    <>
      <h1 className="text-4xl">{t.history.title}</h1>

      <div className="mt-6 flex flex-wrap items-end gap-x-4 gap-y-3">
        <SearchField value={filters.search} onSearch={(search) => change({ search })} />
        <DateField label={t.history.from} value={filters.from} max={filters.to} onChange={(from) => change({ from })} />
        <DateField label={t.history.to} value={filters.to} min={filters.from} onChange={(to) => change({ to })} />
      </div>
      <fieldset className="mt-4 flex flex-wrap gap-2">
        <legend className="sr-only">{t.history.status}</legend>
        {STATUSES.map((status) => {
          const { icon: Icon, mark } = STATUS_STYLES[status]
          return (
            <label
              key={status}
              className="flex min-h-11 items-center gap-2 rounded-sm border border-line-strong bg-panel px-3 font-medium transition-colors hover:border-ink has-checked:border-ink has-checked:bg-ink has-checked:text-white has-focus-visible:outline-3 has-focus-visible:outline-offset-2 has-focus-visible:outline-blue"
            >
              <input
                type="checkbox"
                className="peer sr-only"
                checked={filters.statuses.includes(status)}
                onChange={() => toggle(status)}
              />
              <Icon aria-hidden className={`size-4.5 ${mark} peer-checked:text-white`} strokeWidth={2.25} />
              {t.status[status]}
            </label>
          )
        })}
        {filtered && (
          <button
            type="button"
            className="link flex min-h-11 items-center gap-1 px-2"
            onClick={() => setParams({}, { replace: true })}
          >
            <X aria-hidden className="size-4.5" />
            {t.history.clear}
          </button>
        )}
      </fieldset>

      <div className="mt-6">
        {error && !data ? (
          <ErrorNote error={error} onRetry={() => void refetch()} />
        ) : !data ? (
          <Skeleton className="h-96" />
        ) : (
          <>
            <p role="status" className="text-soft">
              {data.total === 0 ? t.history.none : t.history.count(format.number(data.total), data.total)}
            </p>
            {data.items.length > 0 && (
              <ul
                className={`panel mt-3 divide-y divide-line overflow-hidden transition-opacity ${isPlaceholderData ? 'opacity-60' : ''}`}
              >
                {data.items.map((inspection) => (
                  <InspectionRow key={inspection.id} inspection={inspection} />
                ))}
              </ul>
            )}
            {(pages > 1 || filters.page > 1) && (
              <nav aria-label={t.history.pages} className="mt-4 flex items-center justify-between gap-4">
                <button
                  type="button"
                  className="button button-quiet"
                  disabled={filters.page <= 1}
                  onClick={() => change({ page: Math.min(pages, filters.page - 1) })}
                >
                  <ChevronLeft aria-hidden className="size-5" />
                  {t.history.previous}
                </button>
                {data.items.length > 0 && (
                  <p className="text-soft tabular-nums">
                    {t.history.range(first, first + data.items.length - 1, format.number(data.total))}
                  </p>
                )}
                <button
                  type="button"
                  className="button button-quiet"
                  disabled={filters.page >= pages}
                  onClick={() => change({ page: filters.page + 1 })}
                >
                  {t.history.next}
                  <ChevronRight aria-hidden className="size-5" />
                </button>
              </nav>
            )}
          </>
        )}
      </div>
    </>
  )
}

/** Searches when typing pauses, so that each key does not send a request. */
function SearchField({ value, onSearch }: { value: string; onSearch: (value: string) => void }) {
  const { t } = useI18n()
  const [text, setText] = useState(value)
  const [applied, setApplied] = useState(value)
  if (applied !== value) {
    setApplied(value)
    if (text.trim() !== value) setText(value) // changed from outside: filters cleared, "back"
  }
  useEffect(() => {
    if (text.trim() === value) return
    const timer = setTimeout(() => onSearch(text.trim()), 400)
    return () => clearTimeout(timer)
  }, [text, value, onSearch])

  return (
    <label className="relative flex-1 basis-72">
      <span className="mb-1 block text-sm font-medium">{t.history.search}</span>
      <Search aria-hidden className="absolute bottom-3 left-3 size-5 text-soft" />
      <input
        type="search"
        maxLength={100}
        value={text}
        onChange={(event) => setText(event.target.value)}
        className="field w-full pl-10"
      />
    </label>
  )
}

interface DateFieldProps {
  label: string
  value: string
  min?: string
  max?: string
  onChange: (value: string) => void
}

function DateField({ label, value, min, max, onChange }: DateFieldProps) {
  return (
    <label className="max-sm:flex-1">
      <span className="mb-1 block text-sm font-medium">{label}</span>
      <input
        type="date"
        value={value}
        min={min || undefined}
        max={max || undefined}
        onChange={(event) => onChange(event.target.value)}
        className="field w-full"
      />
    </label>
  )
}
