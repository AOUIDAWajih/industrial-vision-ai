import type { ReactNode } from 'react'
import { ErrorNote } from '../components/ErrorNote'
import { Skeleton } from '../components/Skeleton'
import { useModel } from '../hooks/queries'
import { useTitle } from '../hooks/useTitle'
import { useI18n } from '../i18n/context'
import { upperBoundForZero } from '../lib/bounds'
import type { ModelInfo } from '../types/api'

const FIGURES = ['photo', 'heatmap', 'regions']
const REPOSITORY = 'https://github.com/AOUIDAWajih/industrial-vision-ai'

export function ModelPage() {
  const { t } = useI18n()
  useTitle(t.model.title)
  const { data, error, refetch } = useModel()

  return (
    <>
      <h1 className="text-4xl">{t.model.title}</h1>
      <p className="mt-3 max-w-[62ch] text-lg">{t.model.lead}</p>

      <section aria-labelledby="how" className="mt-10">
        <h2 id="how" className="text-3xl">
          {t.model.how}
        </h2>
        <ol className="mt-5 grid gap-x-6 gap-y-8 md:grid-cols-3">
          {t.model.steps.map((step, index) => (
            <li key={step.title}>
              <img
                src={`/model/${FIGURES[index]}.webp`}
                alt={t.model.figureAlt[index]}
                width={560}
                height={560}
                className="aspect-square w-full rounded-md bg-stage"
              />
              <h3 className="mt-4 text-xl">
                {index + 1}. {step.title}
              </h3>
              <p className="mt-1">{step.text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="results" className="mt-14">
        <h2 id="results" className="text-3xl">
          {t.model.results}
        </h2>
        {error && !data ? (
          <div className="mt-4">
            <ErrorNote error={error} onRetry={() => void refetch()} />
          </div>
        ) : !data ? (
          <Skeleton className="mt-5 h-80" />
        ) : (
          <Results model={data} />
        )}
      </section>

      <div className="mt-14 grid gap-12 lg:grid-cols-2 lg:gap-16">
        <section aria-labelledby="limits">
          <h2 id="limits" className="text-3xl">
            {t.model.limits}
          </h2>
          <ul className="mt-4 list-disc space-y-2.5 pl-5 marker:text-line-strong">
            {t.model.limitList.map((limit) => (
              <li key={limit}>{limit}</li>
            ))}
          </ul>
        </section>
        <section aria-labelledby="licence">
          <h2 id="licence" className="text-3xl">
            {t.model.licence}
          </h2>
          <p className="mt-4">{t.model.licenceText}</p>
          <ul className="mt-4 space-y-1">
            <Outside href={REPOSITORY}>{t.model.source}</Outside>
            <Outside href={`${REPOSITORY}/blob/main/docs/model.md`}>{t.model.report}</Outside>
            <Outside href="https://www.mvtec.com/company/research/datasets/mvtec-ad">{t.model.dataset}</Outside>
          </ul>
        </section>
      </div>
    </>
  )
}

function Outside({ href, children }: { href: string; children: ReactNode }) {
  return (
    <li>
      <a href={href} className="link inline-flex min-h-9 items-center">
        {children}
      </a>
    </li>
  )
}

function Results({ model }: { model: ModelInfo }) {
  const { t, format } = useI18n()
  const test = model.test_metrics
  if (!test) return <p className="mt-4">{t.model.unavailable}</p>

  const note = (count: number, total: number) =>
    count === 0 ? t.model.upTo(format.percent(upperBoundForZero(total))) : t.model.share(format.percent(count / total))

  const outcomes = [
    { label: t.model.missed, count: test.defects_accepted, total: test.defective_images },
    { label: t.model.rejected, count: test.good_rejected, total: test.good_images },
    { label: t.model.reviewed, count: test.sent_to_review, total: test.images },
  ]
  const metrics: [string, string][] = [
    [t.model.metrics.image_auroc, format.number(test.image_auroc, 3)],
    [t.model.metrics.pixel_auroc, format.number(test.pixel_auroc, 3)],
    [t.model.metrics.aupro, format.number(test['aupro_0.3'], 3)],
    [t.model.metrics.limits, `${format.number(model.lower_threshold, 3)} / ${format.number(model.upper_threshold, 3)}`],
    [t.model.metrics.method, t.model.metrics.methodValue],
    [t.model.metrics.version, `${model.name}, ${model.version}`],
  ]

  return (
    <>
      <p className="mt-2 max-w-[62ch]">{t.model.resultsNote(test.images)}</p>
      <dl className="mt-5 divide-y divide-line border-y border-line-strong">
        {outcomes.map(({ label, count, total }) => (
          <div key={label} className="grid gap-x-8 gap-y-1 py-4 sm:grid-cols-[9rem_minmax(0,1fr)] sm:items-baseline">
            <dd className="font-display text-3xl font-semibold tabular-nums sm:order-first">
              {t.model.outOf(count, total)}
            </dd>
            <dt className="max-sm:order-first">
              <span className="text-lg font-semibold">{label}</span>
              <span className="block text-soft">{note(count, total)}</span>
            </dt>
          </div>
        ))}
      </dl>
      <h3 className="mt-8 text-xl">{t.model.technical}</h3>
      <dl className="mt-2 max-w-3xl divide-y divide-line border-y border-line">
        {metrics.map(([name, value]) => (
          <div key={name} className="flex flex-wrap justify-between gap-x-8 py-2.5">
            <dt className="text-soft">{name}</dt>
            <dd className="font-medium tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
    </>
  )
}
