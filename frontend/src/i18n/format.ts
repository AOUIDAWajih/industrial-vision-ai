import type { Locale } from './context'

const TAGS: Record<Locale, string> = { fr: 'fr-FR', en: 'en-GB' }

export function createFormats(locale: Locale) {
  const tag = TAGS[locale]
  const day = new Intl.DateTimeFormat(tag, { day: 'numeric', month: 'short', year: 'numeric' })
  const shortDay = new Intl.DateTimeFormat(tag, { day: 'numeric', month: 'short' })
  const moment = new Intl.DateTimeFormat(tag, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })

  const number = (value: number, digits = 0) =>
    value.toLocaleString(tag, { minimumFractionDigits: digits, maximumFractionDigits: digits })
  /** At most `digits` decimals, without useless zeros: for limits typed by a person. */
  const plain = (value: number, digits = 2) => value.toLocaleString(tag, { maximumFractionDigits: digits })

  return {
    number,
    plain,
    score: (value: number) => number(value, 2),
    /** From a share between 0 and 1. */
    percent: (share: number, digits = 0) =>
      share.toLocaleString(tag, { style: 'percent', minimumFractionDigits: digits, maximumFractionDigits: digits }),
    day: (iso: string) => day.format(new Date(iso)),
    moment: (iso: string) => moment.format(new Date(iso)),
    /** `YYYY-MM-DD` is a day of the calendar, not a moment: read it as local time. */
    calendarDay: (date: string) => shortDay.format(new Date(`${date}T00:00:00`)),
    size: (width: number, height: number) => `${width}\u00a0×\u00a0${height}\u00a0px`,
    seconds: (ms: number) => `${number(ms / 1000, 1)}\u00a0s`,
  }
}

export type Formats = ReturnType<typeof createFormats>
