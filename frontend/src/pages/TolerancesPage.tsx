import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, Check, TriangleAlert } from 'lucide-react'
import { type FormEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router'
import { BlobImage } from '../components/BlobImage'
import { ErrorNote } from '../components/ErrorNote'
import { Skeleton } from '../components/Skeleton'
import { StatusLabel } from '../components/StatusLabel'
import { TextField } from '../components/TextField'
import { keys, useCalibration, useRules } from '../hooks/queries'
import { useTitle } from '../hooks/useTitle'
import { useI18n } from '../i18n/context'
import { photoProblem } from '../lib/photo'
import { parseNumber, parseRule, RULES } from '../lib/rules'
import { loadSample } from '../lib/samples'
import { calibrate, deleteCalibration, saveRules } from '../services/api'
import type { Calibration, QualityRules, RuleName, Status } from '../types/api'

export function TolerancesPage() {
  const { t } = useI18n()
  useTitle(t.settings.title)
  const rules = useRules()
  const calibration = useCalibration()
  const { hash } = useLocation()
  const calibrationSection = useRef<HTMLElement>(null)
  const loaded = rules.data !== undefined && calibration.data !== undefined

  // Links to "#calibration" arrive before the content exists.
  useEffect(() => {
    if (loaded && hash === '#calibration') calibrationSection.current?.scrollIntoView()
  }, [loaded, hash])

  const failure = (rules.data === undefined && rules.error) || (calibration.data === undefined && calibration.error)

  return (
    <>
      <h1 className="text-4xl">{t.settings.title}</h1>
      <p className="mt-3 max-w-[62ch] text-lg">{t.settings.lead}</p>

      {failure ? (
        <div className="mt-6">
          <ErrorNote
            error={failure}
            onRetry={() => {
              void rules.refetch()
              void calibration.refetch()
            }}
          />
        </div>
      ) : rules.data === undefined || calibration.data === undefined ? (
        <Skeleton className="mt-8 h-96" />
      ) : (
        <>
          <div className="mt-8 grid gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:gap-10">
            <RulesForm rules={rules.data} calibrated={calibration.data !== null} />
            <Decisions />
          </div>
          <section
            ref={calibrationSection}
            aria-labelledby="calibration"
            className="mt-12 scroll-mt-6 border-t border-line pt-8"
          >
            <h2 id="calibration" className="text-3xl">
              {t.settings.calibration}
            </h2>
            <p className="mt-2 max-w-[62ch]">{t.settings.calibrationLead}</p>
            <CalibrationPanel calibration={calibration.data} />
          </section>
        </>
      )}
    </>
  )
}

type Fields = Record<RuleName, string>

function RulesForm({ rules, calibrated }: { rules: QualityRules; calibrated: boolean }) {
  const { t, format } = useI18n()
  const queryClient = useQueryClient()
  const [fields, setFields] = useState<Fields>(() => {
    const show = (value: number | null) => (value === null ? '' : format.plain(value))
    return {
      max_region_count: show(rules.max_region_count),
      max_total_area_percent: show(rules.max_total_area_percent),
      max_region_length_mm: show(rules.max_region_length_mm),
    }
  })
  const [checked, setChecked] = useState(false)
  const parsed: QualityRules = {
    max_region_count: parseRule('max_region_count', fields.max_region_count),
    max_total_area_percent: parseRule('max_total_area_percent', fields.max_total_area_percent),
    max_region_length_mm: parseRule('max_region_length_mm', fields.max_region_length_mm),
  }
  const save = useMutation({
    mutationFn: saveRules,
    onSuccess: (saved) => queryClient.setQueryData(keys.rules, saved),
  })

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setChecked(true)
    if (!RULES.some((rule) => Number.isNaN(parsed[rule]))) save.mutate(parsed)
  }

  return (
    <form noValidate onSubmit={submit} className="panel self-start p-4 sm:p-6">
      <h2 className="text-xl">{t.settings.limits}</h2>
      <p className="mt-1 text-soft">{t.settings.limitsNote}</p>
      <div className="mt-5 space-y-5">
        {RULES.map((rule) => (
          <TextField
            key={rule}
            label={t.rules[rule]}
            hint={t.settings.hint[rule]}
            unit={t.settings.unit[rule]}
            value={fields[rule]}
            onChange={(value) => {
              setFields({ ...fields, [rule]: value })
              save.reset()
            }}
            error={checked && Number.isNaN(parsed[rule]) ? t.settings.invalid[rule] : undefined}
          />
        ))}
      </div>
      {!calibrated && parsed.max_region_length_mm !== null && (
        <p className="mt-4 flex items-start gap-2">
          <TriangleAlert aria-hidden className="mt-0.5 size-5 shrink-0 text-review" />
          {t.settings.needsCalibration}
        </p>
      )}
      <div className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-3">
        <button type="submit" className="button button-primary" disabled={save.isPending}>
          {save.isPending ? t.settings.saving : t.settings.save}
        </button>
        <Confirmation text={save.isSuccess ? t.settings.saved : null} />
      </div>
      {save.isError && (
        <div className="mt-4">
          <ErrorNote error={save.error} />
        </div>
      )}
    </form>
  )
}

function Confirmation({ text }: { text: string | null }) {
  return (
    <p role="status" className="flex flex-1 basis-56 items-start gap-2 font-medium text-good-ink">
      {text && (
        <>
          <Check aria-hidden className="mt-0.5 size-5 shrink-0" strokeWidth={2.5} />
          {text}
        </>
      )}
    </p>
  )
}

function Decisions() {
  const { t } = useI18n()
  const texts = t.settings.decisions
  const lines: [string, Status][] = [
    [texts.normal, 'CONFORMING'],
    [texts.unsure, 'REVIEW_REQUIRED'],
    [texts.within, 'REVIEW_REQUIRED'],
    [texts.over, 'NON_CONFORMING'],
  ]
  return (
    <section aria-labelledby="decisions">
      <h2 id="decisions" className="text-xl">
        {t.settings.how}
      </h2>
      <table className="mt-3 w-full text-left">
        <thead className="text-sm text-soft">
          <tr>
            <th scope="col" className="py-2 pr-4 font-medium">
              {texts.question}
            </th>
            <th scope="col" className="py-2 font-medium">
              {texts.outcome}
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line border-y border-line">
          {lines.map(([question, status]) => (
            <tr key={question}>
              <td className="py-3 pr-4">
                <span className="flex items-center justify-between gap-3">
                  {question}
                  <ArrowRight aria-hidden className="size-4.5 shrink-0 text-line-strong" />
                </span>
              </td>
              <td className="py-3">
                <StatusLabel status={status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-4 text-soft">{t.settings.never}</p>
    </section>
  )
}

function CalibrationPanel({ calibration }: { calibration: Calibration | null }) {
  const { t, format } = useI18n()
  const queryClient = useQueryClient()
  const [file, setFile] = useState<File | null>(null)
  const [refusal, setRefusal] = useState<unknown>(null)
  const [diameter, setDiameter] = useState('')
  const [checked, setChecked] = useState(false)
  const millimetres = parseNumber(diameter, 1000)
  const validDiameter = millimetres !== null && !Number.isNaN(millimetres)

  const measure = useMutation({
    mutationFn: ({ photo, size }: { photo: File; size: number }) => calibrate(photo, size),
    onSuccess: (saved) => {
      queryClient.setQueryData(keys.calibration, saved)
      setFile(null)
      setChecked(false)
    },
  })
  const removal = useMutation({
    mutationFn: deleteCalibration,
    onSuccess: () => {
      queryClient.setQueryData(keys.calibration, null)
      measure.reset()
    },
  })

  const choose = (photo: File) => {
    const problem = photoProblem(photo)
    setRefusal(problem)
    setFile(problem ? null : photo)
    measure.reset()
    removal.reset()
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setChecked(true)
    if (file && validDiameter) measure.mutate({ photo: file, size: millimetres })
  }

  const failure = refusal ?? measure.error ?? removal.error

  return (
    <div className="mt-6 grid gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:gap-10">
      <form noValidate onSubmit={submit} className="panel self-start p-4 sm:p-6">
        <div className="flex flex-wrap gap-x-6 gap-y-4">
          <div className="grid size-36 shrink-0 place-items-center overflow-hidden rounded-sm bg-stage">
            {file ? (
              <BlobImage blob={file} alt={t.settings.photo} className="size-full object-contain" />
            ) : (
              <span aria-hidden className="size-24 rounded-full border border-dashed border-stage-soft/70" />
            )}
          </div>
          <div className="min-w-0 flex-1 basis-56">
            <p className="font-medium">{t.settings.photo}</p>
            <div className="mt-2 flex flex-col items-start gap-2">
              <PhotoButton onChoose={choose}>{file ? t.inspect.replace : t.inspect.choose}</PhotoButton>
              <button
                type="button"
                className="link min-h-9"
                onClick={() => void loadSample('sound').then(choose, setRefusal)}
              >
                {t.settings.useSample}
              </button>
            </div>
            {checked && !file && <p className="mt-1 text-sm font-medium text-bad-ink">{t.settings.photoMissing}</p>}
          </div>
        </div>
        <div className="mt-5">
          <TextField
            label={t.settings.diameter}
            hint={t.settings.diameterHint}
            unit="mm"
            value={diameter}
            onChange={setDiameter}
            error={checked && !validDiameter ? t.settings.diameterInvalid : undefined}
          />
        </div>
        <div className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-3">
          <button type="submit" className="button button-primary" disabled={measure.isPending}>
            {measure.isPending ? t.settings.calibrating : calibration ? t.settings.recalibrate : t.settings.calibrate}
          </button>
          <Confirmation
            text={measure.isSuccess ? t.settings.calibrated : removal.isSuccess ? t.settings.removed : null}
          />
        </div>
        {failure !== null && (
          <div className="mt-4">
            <ErrorNote error={failure} />
          </div>
        )}
      </form>

      <div>
        {calibration && (
          <div className="mb-6 border-b border-line pb-6">
            <p className="font-display text-2xl font-semibold">
              {t.settings.current(format.number(calibration.mm_per_px, 4))}
            </p>
            <p className="mt-1">
              {t.settings.currentNote(
                format.plain(calibration.outer_diameter_mm),
                format.size(calibration.upload_width, calibration.upload_height),
                format.day(calibration.created_at),
              )}
            </p>
            <button
              type="button"
              className="button button-quiet mt-4"
              disabled={removal.isPending}
              onClick={() => removal.mutate()}
            >
              {t.settings.remove}
            </button>
          </div>
        )}
        <div className="max-w-prose space-y-3 text-soft">
          <p>{t.settings.moved}</p>
          <p>{t.settings.estimate}</p>
        </div>
      </div>
    </div>
  )
}

function PhotoButton({ onChoose, children }: { onChoose: (file: File) => void; children: ReactNode }) {
  const input = useRef<HTMLInputElement>(null)
  return (
    <>
      <input
        ref={input}
        type="file"
        accept="image/jpeg,image/png"
        hidden
        aria-label={typeof children === 'string' ? children : undefined}
        onChange={(event) => {
          const chosen = event.target.files?.[0]
          if (chosen) onChoose(chosen)
          event.target.value = ''
        }}
      />
      <button type="button" className="button button-quiet" onClick={() => input.current?.click()}>
        {children}
      </button>
    </>
  )
}
