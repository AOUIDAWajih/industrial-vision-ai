import { type CSSProperties, useState } from 'react'
import { Link } from 'react-router'
import { useI18n } from '../i18n/context'
import { type Domain, graduations, position, rulerDomain, stack } from '../lib/ruler'
import { useMediaQuery } from '../hooks/useMediaQuery'
import { STATUS_STYLES } from '../lib/status'
import type { ScorePoint, ScoreScale, Status } from '../types/api'

/** The graduated scale shared by every page. Its three zones are the conclusions of the model
 * alone; marks placed on it take the colour of the final result. */
function Scale({ scale, domain }: { scale: ScoreScale; domain: Domain }) {
  const { t, format } = useI18n()
  const lower = position(scale.lower_threshold, domain)
  const upper = position(scale.upper_threshold, domain)
  const typical = position(scale.normal_median, domain)

  return (
    <div aria-hidden className="text-sm text-soft">
      <div className="relative h-3">
        <div className="absolute inset-y-0 left-0 rounded-l-xs bg-good/30" style={{ width: `${lower}%` }} />
        <div className="absolute inset-y-0 bg-review/45" style={{ left: `${lower}%`, right: `${100 - upper}%` }} />
        <div className="absolute inset-y-0 right-0 rounded-r-xs bg-bad/30" style={{ left: `${upper}%` }} />
        {[lower, upper].map((limit) => (
          <div key={limit} className="absolute top-0 h-6 w-px bg-ink" style={{ left: `${limit}%` }} />
        ))}
        <div className="absolute top-0.5 size-2 -translate-x-1/2 rotate-45 bg-ink" style={{ left: `${typical}%` }} />
      </div>
      <div className="relative h-9">
        {graduations(domain).map(({ value, major }) => (
          <div key={value} className="absolute top-0" style={{ left: `${position(value, domain)}%` }}>
            <div className={`w-px bg-line-strong ${major ? 'h-3' : 'h-1.5'}`} />
            {major && <span className="absolute top-3.5 -translate-x-1/2 tabular-nums">{format.number(value, 1)}</span>}
          </div>
        ))}
      </div>
      <div className="relative h-5 font-medium">
        <span className="absolute left-0">{t.ruler.normal}</span>
        <span className="absolute -translate-x-1/2" style={{ left: `${(lower + upper) / 2}%` }}>
          {t.ruler.unsure}
        </span>
        <span className="absolute right-0">{t.ruler.anomaly}</span>
      </div>
      <p className="mt-2 flex items-center gap-1.5">
        <span className="size-2 rotate-45 bg-ink" />
        {t.ruler.typical}
      </p>
    </div>
  )
}

interface ScoreRulerProps {
  scale: ScoreScale
  score: number
  status: Status
}

/** Large version, for one part: a needle at its score. */
export function ScoreRuler({ scale, score, status }: ScoreRulerProps) {
  const { t, format } = useI18n()
  const domain = rulerDomain(scale, [score])
  const left = position(score, domain)
  const { fill, text } = STATUS_STYLES[status]
  const from = { '--from': `${position(scale.normal_median, domain)}%` } as CSSProperties

  return (
    <figure
      role="img"
      aria-label={t.ruler.describe(
        format.score(score),
        format.score(scale.lower_threshold),
        format.score(scale.upper_threshold),
      )}
    >
      <div aria-hidden className="relative h-14">
        <div className="settle absolute inset-y-0" style={{ left: `${left}%`, ...from }}>
          <div className={`absolute top-9 -left-0.5 h-10 w-1 ${fill}`} />
          <span
            className={`absolute top-0 font-display text-3xl font-semibold tabular-nums ${text}`}
            style={{ transform: `translateX(-${left}%)` }}
          >
            {format.score(score)}
          </span>
        </div>
      </div>
      <Scale scale={scale} domain={domain} />
    </figure>
  )
}

/** One line of the history. Always the same range for a model, so that lines can be compared. */
export function MiniRuler({ scale, score, status }: ScoreRulerProps) {
  const domain = rulerDomain(scale)
  const lower = position(scale.lower_threshold, domain)
  const upper = position(scale.upper_threshold, domain)
  return (
    <div aria-hidden className="relative h-5 w-full min-w-24">
      <div className="absolute inset-x-0 top-2 flex h-1">
        <div className="bg-good/30" style={{ width: `${lower}%` }} />
        <div className="bg-review/45" style={{ width: `${upper - lower}%` }} />
        <div className="flex-1 bg-bad/30" />
      </div>
      <div
        className={`absolute inset-y-0 w-1 -translate-x-1/2 ${STATUS_STYLES[status].fill}`}
        style={{ left: `${position(score, domain)}%` }}
      />
    </div>
  )
}

/** Every inspected part as a dot stacked above the scale. */
export function DotRuler({ scale, points }: { scale: ScoreScale; points: ScorePoint[] }) {
  const { t, format } = useI18n()
  const [active, setActive] = useState<string | null>(null)
  const columns = useMediaQuery('(min-width: 640px)') ? 72 : 36
  const domain = rulerDomain(
    scale,
    points.map((point) => point.score),
  )
  const marks = stack(points, domain, columns)
  const tallest = Math.max(...marks.map((mark) => mark.level + 1), 1)
  const levels = Math.max(4, tallest) + 1
  const shown = marks.find((mark) => mark.point.id === active)

  return (
    <figure>
      <p className="sr-only">{t.overview.scaleAria(points.length)}</p>
      <div aria-hidden>
        {/* Dots are square cells: the height follows the width, up to twelve levels, then they flatten. */}
        <div
          className="relative w-full"
          style={{ aspectRatio: `${columns} / ${Math.min(13, levels)}` }}
          onMouseLeave={() => setActive(null)}
        >
          {marks.map(({ point, column, level }) => (
            <Link
              key={point.id}
              to={`/inspections/${point.id}`}
              tabIndex={-1}
              onMouseEnter={() => setActive(point.id)}
              className="group absolute p-[1px]"
              style={{
                left: `${(100 * column) / columns}%`,
                bottom: `${(100 * level) / levels}%`,
                width: `${100 / columns}%`,
                height: `${100 / levels}%`,
              }}
            >
              <span
                className={`block size-full rounded-full group-hover:outline-2 group-hover:outline-ink ${STATUS_STYLES[point.status].fill}`}
              />
            </Link>
          ))}
          {shown && (
            <div
              className="pointer-events-none absolute z-10 rounded-sm bg-ink px-2.5 py-1.5 text-sm whitespace-nowrap text-white"
              style={{
                left: `${(100 * (shown.column + 0.5)) / columns}%`,
                bottom: `calc(${(100 * (shown.level + 1)) / levels}% + 6px)`,
                transform: `translateX(-${(100 * shown.column) / columns}%)`,
              }}
            >
              <span className="font-semibold">{shown.point.reference}</span>
              <br />
              {t.status[shown.point.status]}, {format.score(shown.point.score)}
            </div>
          )}
        </div>
        <Scale scale={scale} domain={domain} />
      </div>
    </figure>
  )
}
