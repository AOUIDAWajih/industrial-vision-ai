import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { type InspectionStep, inspect } from '../services/api'
import { whenReady } from '../services/server'
import { keys } from './queries'

export type RunStep = InspectionStep | { name: 'waiting' }

/** Send a photo, follow its progress, then open the result. */
export function useInspectionRun() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const controller = useRef<AbortController | null>(null)
  const [step, setStep] = useState<RunStep | null>(null)
  const [error, setError] = useState<unknown>(null)

  const cancel = useCallback(() => {
    controller.current?.abort()
    controller.current = null
    setStep(null)
    setError(null)
  }, [])

  useEffect(() => () => controller.current?.abort(), [])

  const start = useCallback(
    async (file: File) => {
      cancel()
      const run = new AbortController()
      controller.current = run
      // Only announced if the server is really asleep.
      const slow = setTimeout(() => setStep({ name: 'waiting' }), 1_500)
      setStep({ name: 'sending', share: 0 })
      try {
        await whenReady()
        clearTimeout(slow)
        const result = await inspect(file, { signal: run.signal, onStep: setStep })
        const { original } = result.images
        // Same pixels as the stored photo unless it was reduced: no need to download it back.
        if (original && result.upload_width === result.image_width) {
          queryClient.setQueryData(['image', original], file)
        }
        queryClient.setQueryData(keys.inspection(result.id), result)
        void queryClient.invalidateQueries({ queryKey: keys.inspections, refetchType: 'none' })
        void navigate(`/inspections/${result.id}`)
      } catch (caught) {
        if (run.signal.aborted) return
        setStep(null)
        setError(caught)
      } finally {
        clearTimeout(slow)
      }
    },
    [cancel, navigate, queryClient],
  )

  return { step, error, start, cancel }
}
