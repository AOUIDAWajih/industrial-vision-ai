import { useI18n } from '../i18n/context'

/** Grey shape of the content to come. */
export function Skeleton({ className }: { className: string }) {
  const { t } = useI18n()
  return (
    <div className={`animate-pulse rounded-md bg-line/70 motion-reduce:animate-none ${className}`}>
      <span className="sr-only">{t.loading}</span>
    </div>
  )
}
