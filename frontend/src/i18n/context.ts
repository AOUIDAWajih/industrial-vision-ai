import { createContext, useContext } from 'react'
import type { Messages } from './en'
import type { Formats } from './format'

export const LOCALES = ['fr', 'en'] as const
export type Locale = (typeof LOCALES)[number]

export interface I18n {
  locale: Locale
  setLocale: (locale: Locale) => void
  t: Messages
  format: Formats
}

export const I18nContext = createContext<I18n | null>(null)

export function useI18n(): I18n {
  const value = useContext(I18nContext)
  if (!value) throw new Error('useI18n needs an I18nProvider')
  return value
}
