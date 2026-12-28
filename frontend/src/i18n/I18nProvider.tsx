import { type ReactNode, useCallback, useEffect, useMemo, useState } from 'react'
import { readStored, store } from '../services/workspace'
import { I18nContext, LOCALES, type Locale } from './context'
import { en } from './en'
import { createFormats } from './format'
import { fr } from './fr'

const STORAGE_KEY = 'iva.locale'
const MESSAGES = { en, fr }

function initialLocale(): Locale {
  const stored = readStored(STORAGE_KEY)
  const known = LOCALES.find((locale) => locale === stored)
  return known ?? (navigator.language.toLowerCase().startsWith('fr') ? 'fr' : 'en')
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [locale, setState] = useState(initialLocale)

  const setLocale = useCallback((next: Locale) => {
    store(STORAGE_KEY, next)
    setState(next)
  }, [])

  useEffect(() => {
    document.documentElement.lang = locale
  }, [locale])

  const value = useMemo(
    () => ({ locale, setLocale, t: MESSAGES[locale], format: createFormats(locale) }),
    [locale, setLocale],
  )
  return <I18nContext value={value}>{children}</I18nContext>
}
