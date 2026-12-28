import { Bench } from '../components/Bench'
import { useTitle } from '../hooks/useTitle'
import { useI18n } from '../i18n/context'

export function InspectPage() {
  const { t } = useI18n()
  useTitle(t.inspect.title)
  return (
    <>
      <h1 className="mb-6 text-4xl md:mb-8">{t.inspect.title}</h1>
      <Bench />
    </>
  )
}
