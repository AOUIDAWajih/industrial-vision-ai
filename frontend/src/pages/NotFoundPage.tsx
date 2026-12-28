import { Link } from 'react-router'
import { useTitle } from '../hooks/useTitle'
import { useI18n } from '../i18n/context'

export function NotFoundPage() {
  const { t } = useI18n()
  useTitle(t.notFound.title)
  return (
    <div className="max-w-prose">
      <h1 className="text-4xl">{t.notFound.title}</h1>
      <p className="mt-3">{t.notFound.note}</p>
      <Link to="/" className="button button-primary mt-6">
        {t.notFound.back}
      </Link>
    </div>
  )
}
