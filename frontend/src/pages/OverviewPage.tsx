import { ArrowRight } from 'lucide-react'
import { lazy, Suspense, useState } from 'react'
import { Link } from 'react-router'
import { Bench } from '../components/Bench'
import { ErrorNote } from '../components/ErrorNote'
import { DotRuler, MiniRuler } from '../components/Ruler'
import { SegmentedControl } from '../components/SegmentedControl'
import { Skeleton } from '../components/Skeleton'
import { StatusLabel } from '../components/StatusLabel'
import { useLatest, useStatistics } from '../hooks/queries'
import { useTitle } from '../hooks/useTitle'
import { useI18n } from '../i18n/context'
import { STATUS_STYLES } from '../lib/status'
import { workspaceHasBeenUsed } from '../services/workspace'
import { type DayCounts, type Statistics, STATUSES } from '../types/api'

const DailyChart = lazy(() => import('../components/DailyChart'))
const PERIODS = [7, 30, 90]

export function OverviewPage() {
  const { t } = useI18n()
  useTitle(t.overview.title)
  const used = workspaceHasBeenUsed()
  const [days, setDays] = useState(30)
  const { data, error, refetch } = useStatistics(days, used)

  // A first visit shows the work bench at once, without waiting for the server.
  const empty = !used || (data?.total === 0 && days === 30)
  if (empty) return <Welcome />
  if (error && !data) return <ErrorNote error={error} onRetry={() => void refetch()} />
  if (!data) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-12 max-w-xl" />
        <Skeleton className="h-72" />
        <Skeleton className="h-72" />
      </div>
    )
  }
  return <Figures data={data} days={days} onDays={setDays} />
}

function Welcome() {
  const { t } = useI18n()
  return (
    <>
      <h1 className="text-4xl md:text-5xl">{t.inspect.welcome}</h1>
      <p className="mt-3 mb-7 max-w-[62ch] text-lg md:mb-9">{t.inspect.lead}</p>
      <Bench />
    </>
  )
}

interface FiguresProps {
  data: Statistics
  days: number
  onDays: (days: number) => void
}

function Figures({ data, days, onDays }: FiguresProps) {
  const { t, format } = useI18n()
  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
        <h1 className="text-4xl md:text-5xl">
          {data.total === 0
            ? t.overview.nothing(days)
            : t.overview.heading(format.number(data.total), data.total, days)}
        </h1>
        <SegmentedControl
          label={t.overview.period}
          value={String(days)}
          onChange={(value) => onDays(Number(value))}
          options={PERIODS.map((period) => ({ value: String(period), label: t.overview.days(period) }))}
        />
      </div>

      <Breakdown data={data} />

      <section aria-labelledby="scale" className="panel mt-8 p-4 sm:p-6">
        <h2 id="scale" className="text-xl">
          {t.overview.scale}
        </h2>
        {data.score_scale && data.scores.length > 0 ? (
          <>
            <p className="mt-1 max-w-[68ch] text-soft">{t.overview.scaleNote}</p>
            <div className="mt-4">
              <DotRuler scale={data.score_scale} points={data.scores} />
            </div>
          </>
        ) : (
          <p className="mt-2 text-soft">{t.overview.noScores}</p>
        )}
      </section>

      <div className="mt-8 grid gap-8 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
        <PerDay days={data.days} />
        <Latest />
      </div>
    </>
  )
}

/** One bar for the whole period; each status opens the matching part of the history. */
function Breakdown({ data }: { data: Statistics }) {
  const { t, format } = useI18n()
  if (data.total === 0) return null
  return (
    <section aria-label={t.overview.breakdown} className="mt-6">
      <div aria-hidden className="flex h-2.5 gap-0.5 overflow-hidden rounded-xs">
        {STATUSES.filter((status) => data.by_status[status] > 0).map((status) => (
          <div key={status} className={STATUS_STYLES[status].fill} style={{ flexGrow: data.by_status[status] }} />
        ))}
      </div>
      <ul className="mt-3 flex flex-wrap gap-x-8 gap-y-1">
        {STATUSES.map((status) => (
          <li key={status}>
            <Link
              to={`/history?status=${status}`}
              className="inline-flex min-h-11 items-center gap-2 underline-offset-4 hover:underline"
            >
              <span className="font-display text-2xl font-semibold tabular-nums">
                {format.number(data.by_status[status])}
              </span>{' '}
              <StatusLabel status={status} />
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

function PerDay({ days }: { days: DayCounts[] }) {
  const { t, format } = useI18n()
  const [asTable, setAsTable] = useState(false)
  const active = days.filter((day) => STATUSES.some((status) => day[status] > 0)).toReversed()

  return (
    <section aria-labelledby="per-day" className="panel p-4 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-x-4">
        <h2 id="per-day" className="text-xl">
          {t.overview.perDay}
        </h2>
        {active.length > 0 && (
          <button type="button" className="link min-h-11" onClick={() => setAsTable(!asTable)}>
            {asTable ? t.overview.asChart : t.overview.asTable}
          </button>
        )}
      </div>
      {active.length === 0 ? (
        <p className="mt-2 text-soft">{t.overview.noScores}</p>
      ) : asTable ? (
        <div className="mt-2 max-h-72 overflow-auto">
          <table className="w-full text-right tabular-nums">
            <thead className="sticky top-0 bg-panel text-sm text-soft">
              <tr>
                <th scope="col" className="py-2 text-left font-medium">
                  {t.overview.day}
                </th>
                {STATUSES.map((status) => (
                  <th key={status} scope="col" className="py-2 pl-3 font-medium">
                    {t.status[status]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-line border-t border-line">
              {active.map((day) => (
                <tr key={day.day}>
                  <th scope="row" className="py-2 text-left font-medium whitespace-nowrap">
                    {format.calendarDay(day.day)}
                  </th>
                  {STATUSES.map((status) => (
                    <td key={status} className="py-2 pl-3">
                      {day[status]}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div aria-hidden className="mt-3">
          <div className="h-60 lg:h-88">
            <Suspense fallback={<Skeleton className="h-full" />}>
              <DailyChart days={days} />
            </Suspense>
          </div>
          <ul className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-sm">
            {STATUSES.map((status) => (
              <li key={status} className="flex items-center gap-1.5">
                <span className={`size-3 rounded-xs ${STATUS_STYLES[status].fill}`} />
                {t.status[status]}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}

function Latest() {
  const { t, format } = useI18n()
  const { data, error, refetch } = useLatest(true)
  return (
    <section aria-labelledby="latest" className="panel flex flex-col">
      <h2 id="latest" className="px-4 pt-4 text-xl sm:px-6 sm:pt-6">
        {t.overview.latest}
      </h2>
      {error && !data ? (
        <div className="p-4 sm:px-6">
          <ErrorNote error={error} onRetry={() => void refetch()} />
        </div>
      ) : !data ? (
        <Skeleton className="m-4 h-60 sm:mx-6" />
      ) : (
        <ul className="mt-3 divide-y divide-line border-t border-line">
          {data.items.map(({ id, reference, status, score, score_scale: scale, created_at: date }) => (
            <li
              key={id}
              className="relative grid grid-cols-[minmax(0,1fr)_minmax(0,7rem)] items-center gap-x-4 px-4 py-2 transition-colors hover:bg-ground sm:px-6"
            >
              <div>
                <StatusLabel status={status} />
                <p className="text-sm text-soft">
                  <Link to={`/inspections/${id}`} className="font-medium after:absolute after:inset-0">
                    {reference}
                  </Link>
                  , {format.moment(date)}
                </p>
              </div>
              {score !== null && <MiniRuler scale={scale} score={score} status={status} />}
            </li>
          ))}
        </ul>
      )}
      <Link
        to="/history"
        className="mt-auto flex min-h-12 items-center gap-1.5 border-t border-line px-4 font-medium text-blue hover:underline sm:px-6"
      >
        {t.overview.all}
        <ArrowRight aria-hidden className="size-4.5" />
      </Link>
    </section>
  )
}
