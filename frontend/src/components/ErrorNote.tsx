import { CircleAlert } from 'lucide-react'
import { useErrorText } from '../hooks/useErrorText'
import { useI18n } from '../i18n/context'

export function ErrorNote({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t } = useI18n()
  const text = useErrorText()
  return (
    <div role="alert" className="flex flex-wrap items-center gap-x-4 gap-y-2 text-bad-ink">
      <p className="flex items-start gap-2 font-medium">
        <CircleAlert aria-hidden className="mt-0.5 size-5 shrink-0" />
        {text(error)}
      </p>
      {onRetry && (
        <button type="button" className="button button-quiet" onClick={onRetry}>
          {t.server.retry}
        </button>
      )}
    </div>
  )
}
