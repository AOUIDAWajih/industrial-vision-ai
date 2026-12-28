import { useQueryClient } from '@tanstack/react-query'
import { LoaderCircle, Unplug } from 'lucide-react'
import { useSyncExternalStore } from 'react'
import { useI18n } from '../i18n/context'
import { serverState, subscribe } from '../services/server'

/** Explains the wait when the free host starts the API again. */
export function ServerBanner() {
  const { t } = useI18n()
  const queryClient = useQueryClient()
  const state = useSyncExternalStore(subscribe, serverState)

  return (
    <div role="status">
      {state !== 'ok' && (
        <div className="border-b border-line bg-blue-wash">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5 sm:px-6">
            {state === 'waking' ? (
              <p className="flex items-start gap-2">
                <LoaderCircle
                  aria-hidden
                  className="mt-0.5 size-5 shrink-0 animate-spin text-blue motion-reduce:animate-none"
                />
                {t.server.waking}
              </p>
            ) : (
              <>
                <p className="flex items-start gap-2 font-medium">
                  <Unplug aria-hidden className="mt-0.5 size-5 shrink-0 text-blue" />
                  {t.server.unreachable}
                </p>
                <button
                  type="button"
                  className="link"
                  onClick={() => void queryClient.refetchQueries({ type: 'active' })}
                >
                  {t.server.retry}
                </button>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
