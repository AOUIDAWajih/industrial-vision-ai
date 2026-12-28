/** The free host stops the API after 15 idle minutes and needs a minute or two to start it again.
 * Every request first goes through `whenReady`, which only calls the API after a long silence, and
 * stops as soon as it answers: polling would keep the server awake and use up its monthly hours. */

import { ApiError } from './apiError'

// The API base URL comes from the build environment (VITE_API_URL). The localhost fallback only
// applies to the dev server, so a misconfigured production build fails visibly.
const configuredUrl = import.meta.env.VITE_API_URL || (import.meta.env.DEV ? 'http://localhost:8100' : '')
export const API_URL = configuredUrl.replace(/\/+$/, '')

export type ServerState = 'ok' | 'waking' | 'unreachable'

const TRUSTED_FOR = 10 * 60_000
const GIVE_UP_AFTER = 5 * 60_000
const RETRY_DELAY = 4_000
const SHOW_AFTER = 2_500

let state: ServerState = 'ok'
let lastAnswer = 0
let pending: Promise<void> | null = null
const listeners = new Set<() => void>()

function publish(next: ServerState): void {
  if (next === state) return
  state = next
  for (const listener of listeners) listener()
}

export function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export const serverState = (): ServerState => state

/** Called after each answer of the API, and after each failure to reach it. */
export function reportAnswer(reached: boolean): void {
  lastAnswer = reached ? Date.now() : 0
  if (reached) publish('ok')
}

async function isAwake(): Promise<boolean> {
  try {
    const response = await fetch(`${API_URL}/ready`, { signal: AbortSignal.timeout(90_000) })
    if (response.ok) return true
    // The API runs without its model or its database: let each request report its own error.
    const body: unknown = await response.json()
    return typeof body === 'object' && body !== null && 'database' in body
  } catch {
    return false
  }
}

async function wakeUp(): Promise<void> {
  const start = Date.now()
  const slow = setTimeout(() => publish('waking'), SHOW_AFTER)
  try {
    while (!(await isAwake())) {
      if (Date.now() - start > GIVE_UP_AFTER) {
        publish('unreachable')
        throw new ApiError('UNREACHABLE', null)
      }
      await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY))
    }
    reportAnswer(true)
  } finally {
    clearTimeout(slow)
  }
}

export function whenReady(): Promise<void> {
  if (Date.now() - lastAnswer < TRUSTED_FOR) return Promise.resolve()
  pending ??= wakeUp().finally(() => {
    pending = null
  })
  return pending
}
