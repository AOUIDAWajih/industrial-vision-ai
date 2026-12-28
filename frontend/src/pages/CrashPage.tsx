import { useTitle } from '../hooks/useTitle'
import { useI18n } from '../i18n/context'

/** Also seen when the site is updated while a tab is open: the old files are gone, reloading helps. */
export function CrashPage() {
  const { t } = useI18n()
  useTitle(t.crash.title)
  return (
    <div role="alert" className="max-w-prose">
      <h1 className="text-4xl">{t.crash.title}</h1>
      <p className="mt-3">{t.crash.note}</p>
      <button type="button" className="button button-primary mt-6" onClick={() => window.location.reload()}>
        {t.crash.reload}
      </button>
    </div>
  )
}
