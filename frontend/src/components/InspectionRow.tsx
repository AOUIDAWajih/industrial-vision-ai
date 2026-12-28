import { Link } from 'react-router'
import { useI18n } from '../i18n/context'
import type { InspectionSummary } from '../types/api'
import { MiniRuler } from './Ruler'
import { StatusLabel } from './StatusLabel'

/** The whole line opens the inspection; its reference is the link that assistive tools announce. */
export function InspectionRow({ inspection }: { inspection: InspectionSummary }) {
  const { t, format } = useI18n()
  const {
    id,
    reference,
    filename,
    status,
    score,
    score_scale: scale,
    region_count: regions,
    created_at: date,
  } = inspection
  return (
    <li className="relative grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-6 gap-y-1.5 px-4 py-3 transition-colors hover:bg-ground md:grid-cols-[minmax(0,1.3fr)_9.5rem_minmax(0,1fr)_7rem_11rem]">
      <div className="min-w-0">
        <Link to={`/inspections/${id}`} className="font-semibold after:absolute after:inset-0">
          {reference}
        </Link>
        <p className="truncate text-sm text-soft">{filename}</p>
      </div>
      <div className="max-md:justify-self-end">
        <StatusLabel status={status} />
      </div>
      <div className="flex items-center gap-3 max-md:col-span-2">
        {score !== null && (
          <>
            <MiniRuler scale={scale} score={score} status={status} />
            <span className="w-9 text-right tabular-nums">
              <span className="sr-only">{t.ruler.score} </span>
              {format.score(score)}
            </span>
          </>
        )}
      </div>
      <p className="text-sm text-soft">{score !== null && t.result.regions(regions)}</p>
      <p className="text-sm text-soft max-md:justify-self-end md:text-right">
        <time dateTime={date}>{format.moment(date)}</time>
      </p>
    </li>
  )
}
