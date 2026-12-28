import { useI18n } from '../i18n/context'
import { STATUS_STYLES } from '../lib/status'
import type { Status } from '../types/api'

export function StatusLabel({ status }: { status: Status }) {
  const { t } = useI18n()
  const { icon: Icon, mark, text } = STATUS_STYLES[status]
  return (
    <span className={`inline-flex items-center gap-1.5 font-semibold whitespace-nowrap ${text}`}>
      <Icon aria-hidden className={`size-4.5 shrink-0 ${mark}`} strokeWidth={2.25} />
      {t.status[status]}
    </span>
  )
}
