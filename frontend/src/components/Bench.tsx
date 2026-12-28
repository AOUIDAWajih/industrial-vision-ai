import { ImageUp, RefreshCw, X } from 'lucide-react'
import { type DragEvent, useEffect, useRef, useState } from 'react'
import { useErrorText } from '../hooks/useErrorText'
import { type RunStep, useInspectionRun } from '../hooks/useInspectionRun'
import { useI18n } from '../i18n/context'
import { NUT_OUTLINE } from '../lib/outline'
import { photoProblem } from '../lib/photo'
import { loadSample, type Sample, SAMPLES, thumbnailOf } from '../lib/samples'
import type { ApiError } from '../services/apiError'
import { BlobImage } from './BlobImage'

/** Choose a photo, check it, send it. */
export function Bench() {
  const { t } = useI18n()
  const errorText = useErrorText()
  const [file, setFile] = useState<File | null>(null)
  const [sample, setSample] = useState<Sample | null>(null)
  const [problem, setProblem] = useState<ApiError | 'sample' | null>(null)
  const { step, error, start, cancel } = useInspectionRun()
  const failure = error ?? problem
  const message = failure === null ? null : failure === 'sample' ? t.inspect.sampleFailed : errorText(failure)

  const choose = (chosen: File, from: Sample | null = null) => {
    cancel()
    const refusal = photoProblem(chosen)
    setProblem(refusal)
    setFile(refusal ? null : chosen)
    setSample(refusal ? null : from)
  }

  const clear = () => {
    cancel()
    setProblem(null)
    setFile(null)
    setSample(null)
  }

  const chooseSample = async (name: Sample) => {
    try {
      choose(await loadSample(name), name)
    } catch {
      setProblem('sample')
    }
  }

  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_24rem] lg:gap-10">
      <Stage
        file={file}
        step={step}
        message={message}
        onChoose={choose}
        onClear={clear}
        onStart={() => file && void start(file)}
        onCancel={cancel}
      />

      <div className="space-y-8">
        <section aria-labelledby="samples">
          <h2 id="samples" className="text-xl">
            {t.inspect.samples}
          </h2>
          <ul className="mt-4 grid grid-cols-3 gap-x-3 gap-y-4 sm:grid-cols-4 lg:grid-cols-3">
            {SAMPLES.map((name) => (
              <li key={name}>
                <button
                  type="button"
                  aria-pressed={sample === name}
                  disabled={step !== null}
                  onClick={() => void chooseSample(name)}
                  className="group block w-full rounded-sm text-left text-sm font-medium disabled:cursor-not-allowed disabled:opacity-60"
                >
                  <img
                    src={thumbnailOf(name)}
                    alt=""
                    width={240}
                    height={240}
                    className="aspect-square w-full rounded-sm bg-stage object-contain outline-offset-2 transition-[outline-color] group-enabled:group-hover:outline-2 group-enabled:group-hover:outline-line-strong group-aria-pressed:outline-3! group-aria-pressed:outline-blue!"
                  />
                  <span className="mt-1.5 block leading-snug">{t.inspect.sample[name]}</span>
                </button>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-sm text-soft">{t.inspect.samplesNote}</p>
        </section>

        <section aria-labelledby="conditions" className="border-t border-line pt-6">
          <h2 id="conditions" className="text-xl">
            {t.inspect.conditions}
          </h2>
          <ul className="mt-3 list-disc space-y-1.5 pl-5 marker:text-line-strong">
            {t.inspect.conditionList.map((condition) => (
              <li key={condition}>{condition}</li>
            ))}
          </ul>
          <p className="mt-4 text-sm text-soft">{t.inspect.privacy}</p>
        </section>
      </div>
    </div>
  )
}

interface StageProps {
  file: File | null
  step: RunStep | null
  message: string | null
  onChoose: (file: File) => void
  onClear: () => void
  onStart: () => void
  onCancel: () => void
}

function Stage({ file, step, message, onChoose, onClear, onStart, onCancel }: StageProps) {
  const { t } = useI18n()
  const input = useRef<HTMLInputElement>(null)
  const stage = useRef<HTMLElement>(null)
  const [over, setOver] = useState(false)
  const busy = step !== null

  // A photo dropped beside the stage must not replace the page.
  useEffect(() => {
    const prevent = (event: globalThis.DragEvent) => event.preventDefault()
    window.addEventListener('dragover', prevent)
    window.addEventListener('drop', prevent)
    return () => {
      window.removeEventListener('dragover', prevent)
      window.removeEventListener('drop', prevent)
    }
  }, [])

  // On a phone, the examples are below the stage: bring the chosen photo back into view.
  useEffect(() => {
    if (file && stage.current && stage.current.getBoundingClientRect().top < 0) {
      stage.current.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }, [file])

  const drop = (event: DragEvent) => {
    event.preventDefault()
    setOver(false)
    const dropped = event.dataTransfer.files[0]
    if (dropped && !busy) onChoose(dropped)
  }

  return (
    <section
      ref={stage}
      aria-label={file ? t.inspect.preview : t.inspect.addTitle}
      className="on-stage scroll-mt-4 self-start overflow-hidden rounded-md bg-stage text-white"
      onDragOver={(event) => {
        event.preventDefault()
        if (!busy) setOver(true)
      }}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOver(false)
      }}
      onDrop={drop}
    >
      <input
        ref={input}
        type="file"
        accept="image/jpeg,image/png"
        hidden
        aria-label={t.inspect.choose}
        onChange={(event) => {
          const chosen = event.target.files?.[0]
          if (chosen) onChoose(chosen)
          event.target.value = '' // choosing the same file again must work
        }}
      />

      <div className="relative aspect-square max-h-[70svh] w-full overflow-hidden">
        {file ? (
          <BlobImage blob={file} alt={t.inspect.preview} className="size-full object-contain" />
        ) : (
          <>
            <svg aria-hidden viewBox="0 0 100 100" className="absolute inset-0 size-full p-[5%]">
              <path
                d={NUT_OUTLINE}
                fill="none"
                vectorEffect="non-scaling-stroke"
                strokeWidth={over ? 3 : 1.5}
                strokeDasharray={over ? undefined : '7 6'}
                className={over ? 'stroke-white' : 'stroke-stage-soft/70'}
              />
            </svg>
            <div className="absolute inset-0 grid place-content-center justify-items-center gap-4 p-6 text-center">
              <ImageUp aria-hidden className="size-9 text-stage-soft" strokeWidth={1.5} />
              <div>
                <p className="font-display text-2xl font-semibold">
                  {over ? (
                    t.inspect.dropActive
                  ) : (
                    <>
                      <span className="pointer-coarse:hidden">{t.inspect.dropTitle}</span>
                      <span className="hidden pointer-coarse:inline">{t.inspect.addTitle}</span>
                    </>
                  )}
                </p>
                <p className="mt-1 text-stage-soft">{t.inspect.dropOr}</p>
              </div>
              <button
                type="button"
                className="button bg-white text-ink enabled:hover:bg-stage-soft"
                onClick={() => input.current?.click()}
              >
                {t.inspect.choose}
              </button>
            </div>
          </>
        )}
        {step?.name === 'analysing' && (
          <div aria-hidden className="scan absolute inset-0">
            <div className="h-0.5 -translate-y-1/2 bg-white shadow-[0_0_24px_6px_rgb(255_255_255/0.45)]" />
          </div>
        )}
        {over && file && <div className="absolute inset-0 border-4 border-white bg-stage/60" />}
      </div>

      {message && (
        <p role="alert" className="border-t border-stage-line px-4 py-3 font-medium text-[#ffb4ab]">
          {file && !busy ? `${t.inspect.failed}. ` : ''}
          {message}
        </p>
      )}

      {file && (
        <div className="border-t border-stage-line p-4">
          {step ? (
            <Progress step={step} onCancel={onCancel} />
          ) : (
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                className="button bg-white text-ink enabled:hover:bg-stage-soft max-sm:w-full"
                onClick={onStart}
              >
                {message ? t.inspect.again : t.inspect.run}
              </button>
              <button
                type="button"
                className="button border border-stage-line text-white enabled:hover:border-white"
                onClick={() => input.current?.click()}
              >
                <RefreshCw aria-hidden className="size-4.5" />
                {t.inspect.replace}
              </button>
              <button
                type="button"
                className="button border border-stage-line text-white enabled:hover:border-white"
                onClick={onClear}
              >
                <X aria-hidden className="size-4.5" />
                {t.inspect.remove}
              </button>
              <p className="min-w-0 flex-1 basis-32 truncate text-right text-sm text-stage-soft max-sm:hidden">
                {file.name}
              </p>
            </div>
          )}
        </div>
      )}
    </section>
  )
}

function Progress({ step, onCancel }: { step: RunStep; onCancel: () => void }) {
  const { t, format } = useI18n()
  const texts = t.inspect.steps
  const title = step.name === 'sending' ? texts.sending(format.percent(step.share)) : texts[step.name]
  const note = {
    waiting: texts.waitingNote,
    sending: '',
    queued: texts.queuedNote,
    analysing: texts.analysingNote,
  }[step.name]

  return (
    <div className="flex items-center gap-4">
      <div className="min-w-0 flex-1">
        <p className="flex justify-between gap-4 font-semibold">
          <span role="status">{title}</span>
          {step.name !== 'sending' && <Elapsed key={step.name} />}
        </p>
        {step.name === 'sending' ? (
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-stage-raised">
            <div className="h-full bg-white transition-[width]" style={{ width: `${100 * step.share}%` }} />
          </div>
        ) : (
          <p className="mt-0.5 text-sm text-stage-soft">{note}</p>
        )}
      </div>
      <button
        type="button"
        className="button border border-stage-line text-white enabled:hover:border-white"
        onClick={onCancel}
      >
        {t.inspect.cancel}
      </button>
    </div>
  )
}

/** The API gives no progress during the analysis: showing the time spent is honest, a filling bar
 * would be invented. */
function Elapsed() {
  const { t } = useI18n()
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const start = Date.now()
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - start) / 1000)), 1000)
    return () => clearInterval(timer)
  }, [])
  return <span className="text-stage-soft tabular-nums">{t.inspect.steps.elapsed(seconds)}</span>
}
