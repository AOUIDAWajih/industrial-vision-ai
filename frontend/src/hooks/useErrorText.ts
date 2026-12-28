import { useI18n } from '../i18n/context'
import { ApiError } from '../services/apiError'

/** What went wrong and what to do, in the visitor's language. */
export function useErrorText(): (error: unknown) => string {
  const { t } = useI18n()
  return (error) => (error instanceof ApiError && t.errors[error.code]) || t.errors.UNKNOWN
}
