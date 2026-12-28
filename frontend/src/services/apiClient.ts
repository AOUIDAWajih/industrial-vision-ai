// The API base URL comes from the build environment (VITE_API_URL). The localhost
// fallback only applies to the dev server, so a misconfigured production build
// fails visibly instead of silently calling a developer machine.
const configuredUrl = import.meta.env.VITE_API_URL || (import.meta.env.DEV ? 'http://localhost:8100' : '')

export const API_URL = configuredUrl.replace(/\/+$/, '')

export class ApiError extends Error {
  /** HTTP status, or null when the server could not be reached at all. */
  readonly status: number | null

  constructor(message: string, status: number | null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export async function apiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, { headers: { Accept: 'application/json' }, signal })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError('The inspection API is unreachable.', null)
  }

  if (!response.ok) {
    throw new ApiError(`The inspection API responded with HTTP ${response.status}.`, response.status)
  }
  return (await response.json()) as T
}
