import { useEffect } from 'react'
import { useI18n } from '../i18n/context'

export function useTitle(title: string): void {
  const { t } = useI18n()
  useEffect(() => {
    document.title = `${title} - ${t.name}`
  }, [title, t.name])
}
