import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Check, FileDown, Ruler as RulerIcon, ScanSearch, Trash2, X } from 'lucide-react'
import { type ReactNode, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { ErrorNote } from '../components/ErrorNote'
import { ScoreRuler } from '../components/Ruler'
import { Skeleton } from '../components/Skeleton'
import { Viewer } from '../components/Viewer'
import { keys, useInspection } from '../hooks/queries'
import { useTitle } from '../hooks/useTitle'
import { useI18n } from '../i18n/context'
import { saveFile } from '../lib/download'
import { STATUS_STYLES } from '../lib/status'
import { WHOLE, type Zoom, zoomOn } from '../lib/zoom'
import { deleteInspection, getReport } from '../services/api'
import { ApiError } from '../services/apiError'
import type { InspectionDetail, Region, RuleName } from '../types/api'

export function InspectionPage() {
  const { id = '' } = useParams()
  const { t } = useI18n()
  const { data, error, refetch } = useInspection(id)
  useTitle(data?.reference ?? t.history.title)

  if (error && !data) {
    const missing = error instanceof ApiError && ['NOT_FOUND', 'INVALID_REQUEST'].includes(error.code)
    if (!missing) return <ErrorNote error={error} onRetry={() => void refetch()} />
    return (
      <div className="max-w-prose">
        <h1 className="text-4xl">{t.result.notFound}</h1>
        <p className="mt-3">{t.result.notFoundNote}</p>
        <Link to="/history" className="button button-quiet mt-6">
          {t.nav.history}
        </Link>
      </div>
    )
  }
  if (!data) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-28 max-w-xl" />
        <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_26rem]">
          <Skeleton className="aspect-square" />
          <Skeleton className="h-96" />
        </div>
      </div>
    )
  }
  return <Result key={data.id} inspection={data} />
}

function Result({ inspection }: { inspection: InspectionDetail }) {
  const { t, format } = useI18n()
  const { icon: Icon, mark, text } = STATUS_STYLES[inspection.status]
  const [zoom, setZoom] = useState<Zoom>(WHOLE)
  const [selected, setSelected] = useState<number | null>(null)
  const refused = inspection.status === 'UNSUPPORTED_IMAGE'

  const select = (position: number) => {
    const region = inspection.regions.find((item) => item.position === position)
    if (!region || position === selected) {
      setSelected(null)
      setZoom(WHOLE)
      return
    }
    setSelected(position)
    setZoom(
      zoomOn({
        x: region.bbox.x / inspection.image_width,
        y: region.bbox.y / inspection.image_height,
        width: region.bbox.width / inspection.image_width,
        height: region.bbox.height / inspection.image_height,
      }),
    )
  }

  return (
    <article className="flex flex-col">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3">
        <Link to="/history" className="inline-flex min-h-11 items-center gap-1.5 font-medium text-soft hover:text-ink">
          <ArrowLeft aria-hidden className="size-4.5" />
          {t.result.back}
        </Link>
        <p className="min-w-0 truncate text-soft">
          <span className="font-semibold text-ink">{inspection.reference}</span>, {format.moment(inspection.created_at)}
        </p>
      </div>

      <header className="mt-3 mb-6">
        <h1 className={`flex items-center gap-3 text-4xl sm:text-5xl ${text}`}>
          <Icon aria-hidden className={`size-9 shrink-0 sm:size-11 ${mark}`} strokeWidth={2.25} />
          {t.status[inspection.status]}
        </h1>
        <p className="mt-3 max-w-[68ch] text-lg">{t.reason[inspection.reason]}</p>
      </header>
      <Actions inspection={inspection} />

      {refused ? (
        <Refusal inspection={inspection} />
      ) : (
        <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_26rem] lg:gap-10">
          <div className="self-start lg:sticky lg:top-6">
            <Viewer
              inspection={inspection}
              zoom={zoom}
              onZoom={(next) => {
                setZoom(next)
                if (next.scale === 1) setSelected(null)
              }}
              selected={selected}
              onSelect={select}
            />
          </div>
          <div className="space-y-8">
            {inspection.score !== null && (
              <section aria-labelledby="score">
                <h2 id="score" className="text-xl">
                  {t.result.score}
                </h2>
                <div className="mt-2">
                  <ScoreRuler scale={inspection.score_scale} score={inspection.score} status={inspection.status} />
                </div>
                <p className="mt-3 text-sm text-soft">{t.ruler.note}</p>
              </section>
            )}
            <Regions inspection={inspection} selected={selected} onSelect={select} />
            <Checks inspection={inspection} />
            <Details inspection={inspection} />
          </div>
        </div>
      )}
    </article>
  )
}

function Refusal({ inspection }: { inspection: InspectionDetail }) {
  const { t } = useI18n()
  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_26rem] lg:gap-10">
      <section aria-labelledby="refusal">
        <h2 id="refusal" className="text-xl">
          {t.result.refusedWhy}
        </h2>
        <ul className="panel mt-4 divide-y divide-line">
          {inspection.unsupported_reasons.map((code) => (
            <li key={code} className="p-4">
              <p className="font-semibold">{t.unsupported[code].title}</p>
              <p className="mt-0.5">{t.unsupported[code].advice}</p>
            </li>
          ))}
        </ul>
        <p className="mt-3 text-sm text-soft">{t.result.refusedNote}</p>
      </section>
      <Details inspection={inspection} />
    </div>
  )
}

interface RegionsProps {
  inspection: InspectionDetail
  selected: number | null
  onSelect: (position: number) => void
}

function Regions({ inspection, selected, onSelect }: RegionsProps) {
  const { t, format } = useI18n()
  const { regions, unlocalised_peak: peak } = inspection
  if (regions.length === 0 && !peak) return null

  const length = (region: Region) =>
    region.length_mm === null
      ? `${format.number(region.length_px)}\u00a0px`
      : `${format.number(region.length_mm, 1)}\u00a0mm`

  return (
    <section aria-labelledby="regions">
      <h2 id="regions" className="text-xl">
        {t.result.regions(regions.length)}
      </h2>
      {regions.length === 0 ? (
        <p className="mt-2">{t.result.unlocalised}</p>
      ) : (
        <>
          <p className="mt-1 text-sm text-soft">{t.result.regionHint}</p>
          <ul className="panel mt-3 divide-y divide-line overflow-hidden">
            {regions.map((region) => (
              <li key={region.position}>
                <button
                  type="button"
                  aria-pressed={selected === region.position}
                  onClick={() => onSelect(region.position)}
                  className="flex min-h-12 w-full items-center gap-3 px-3 py-2 text-left transition-colors hover:bg-ground focus-visible:-outline-offset-3 aria-pressed:bg-blue-wash"
                >
                  <span
                    aria-hidden
                    className="grid size-6 shrink-0 place-items-center rounded-xs bg-frame font-display font-semibold"
                  >
                    {region.position}
                  </span>
                  <span className="sr-only">{t.result.region(region.position)},</span>{' '}
                  <span className="flex flex-1 flex-wrap justify-between gap-x-4">
                    <span>{t.result.ofPart(format.percent(region.area_percent_of_part / 100, 1))}</span>{' '}
                    <span className="text-soft tabular-nums">{t.result.length(length(region))}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}

function Checks({ inspection }: { inspection: InspectionDetail }) {
  const { t, format } = useI18n()
  if (inspection.rule_checks.length === 0) return null

  const value = (rule: RuleName, amount: number) => {
    if (rule === 'max_region_count') return format.number(amount)
    if (rule === 'max_total_area_percent') return format.percent(amount / 100, 1)
    return `${format.number(amount, 1)}\u00a0mm`
  }
  return (
    <section aria-labelledby="checks">
      <h2 id="checks" className="text-xl">
        {t.result.checks}
      </h2>
      <ul className="panel mt-3 divide-y divide-line">
        {inspection.rule_checks.map(({ rule, limit, observed, passed }) => (
          <li key={rule} className="flex items-start gap-3 px-3 py-2.5">
            {passed ? (
              <Check
                role="img"
                aria-label={t.result.passed}
                className="mt-0.5 size-5 shrink-0 text-good"
                strokeWidth={2.75}
              />
            ) : (
              <X
                role="img"
                aria-label={t.result.failed}
                className="mt-0.5 size-5 shrink-0 text-bad"
                strokeWidth={2.75}
              />
            )}
            <span className="flex flex-1 flex-wrap justify-between gap-x-4">
              <span>{t.rules[rule]}</span>{' '}
              <span className="tabular-nums">
                <span className="font-semibold">
                  {observed === null ? t.result.notMeasured : value(rule, observed)}
                </span>
                <span className="text-soft">, {t.result.limit(value(rule, limit))}</span>
              </span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Details({ inspection }: { inspection: InspectionDetail }) {
  const { t, format } = useI18n()
  const upload = format.size(inspection.upload_width, inspection.upload_height)
  const analysed = format.size(inspection.image_width, inspection.image_height)
  const refused = inspection.status === 'UNSUPPORTED_IMAGE'

  return (
    <section aria-labelledby="details">
      <h2 id="details" className="text-xl">
        {t.result.details}
      </h2>
      <dl className="mt-3 divide-y divide-line border-y border-line">
        <Detail name={t.result.file}>{inspection.filename}</Detail>
        <Detail name={t.result.size}>{upload === analysed ? upload : t.result.sizeReduced(upload, analysed)}</Detail>
        {!refused && (
          <Detail name={t.result.calibration}>
            {t.result.calibrationStatus[inspection.calibration.status]}
            {inspection.calibration.status !== 'APPLIED' && (
              <>
                {' '}
                <Link to="/tolerances#calibration" className="link inline-flex items-center gap-1">
                  <RulerIcon aria-hidden className="size-4" />
                  {t.result.calibrate}
                </Link>
              </>
            )}
          </Detail>
        )}
        <Detail name={t.result.duration}>{format.seconds(inspection.analysis_ms)}</Detail>
        <Detail name={t.result.model}>
          {inspection.model.name}, {inspection.model.version}
        </Detail>
        {inspection.expires_at && <Detail name={t.result.expires}>{format.day(inspection.expires_at)}</Detail>}
      </dl>
    </section>
  )
}

function Detail({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[9rem_minmax(0,1fr)] gap-3 py-2 text-[0.9375rem]">
      <dt className="text-soft">{name}</dt>
      <dd className="wrap-anywhere">{children}</dd>
    </div>
  )
}

function Actions({ inspection }: { inspection: InspectionDetail }) {
  const { t } = useI18n()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [asking, setAsking] = useState(false)

  const report = useMutation({
    mutationFn: () => getReport(inspection.id),
    onSuccess: (pdf) => saveFile(pdf, `${inspection.reference}.pdf`),
  })
  const deletion = useMutation({
    mutationFn: () => deleteInspection(inspection.id),
    onSuccess: async () => {
      await navigate('/history')
      queryClient.removeQueries({ queryKey: keys.inspection(inspection.id) })
      await queryClient.invalidateQueries({ queryKey: keys.inspections })
    },
  })

  return (
    // After the result on a phone, above it on a large screen.
    <div className="max-lg:order-last max-lg:mt-10 max-lg:border-t max-lg:border-line max-lg:pt-6 lg:mb-8">
      <div className="flex flex-wrap gap-3">
        <Link to="/inspect" className="button button-primary max-sm:w-full">
          <ScanSearch aria-hidden className="size-5" />
          {t.result.another}
        </Link>
        <button
          type="button"
          className="button button-quiet max-sm:w-full"
          disabled={report.isPending}
          onClick={() => report.mutate()}
        >
          <FileDown aria-hidden className="size-5" />
          {report.isPending ? t.result.pdfBusy : t.result.pdf}
        </button>
        <button
          type="button"
          className="button text-bad-ink hover:bg-bad/10 sm:ml-auto max-sm:w-full"
          onClick={() => setAsking(true)}
        >
          <Trash2 aria-hidden className="size-5" />
          {t.result.delete}
        </button>
      </div>
      {report.isError && (
        <div className="mt-4">
          <ErrorNote error={report.error} />
        </div>
      )}
      <ConfirmDialog
        open={asking}
        title={t.result.deleteTitle(inspection.reference)}
        note={t.result.deleteNote}
        confirm={t.result.deleteConfirm}
        cancel={t.result.keep}
        busy={deletion.isPending}
        error={deletion.error}
        onConfirm={() => deletion.mutate()}
        onClose={() => {
          setAsking(false)
          deletion.reset()
        }}
      />
    </div>
  )
}
