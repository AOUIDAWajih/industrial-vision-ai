export class ApiError extends Error {
  /** Code of the API (docs/api.md), or UNREACHABLE when no usable answer came back. */
  readonly code: string
  /** HTTP status, or null when the server could not be reached at all. */
  readonly status: number | null
  readonly retryAfterSeconds: number | null

  constructor(code: string, status: number | null, message = code, retryAfterSeconds: number | null = null) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
    this.retryAfterSeconds = retryAfterSeconds
  }

  /** The host answered instead of the API, or nothing did: it may be asleep. */
  get isUnreachable(): boolean {
    return this.code === 'UNREACHABLE'
  }
}

/** Read `{"error": {"code", "message"}}`. Anything else comes from a proxy, not from the API. */
export function errorFrom(status: number, body: string, retryAfter: string | null): ApiError {
  try {
    const { error } = JSON.parse(body) as { error?: { code?: unknown; message?: unknown } }
    if (typeof error?.code === 'string') {
      const seconds = Number(retryAfter)
      return new ApiError(error.code, status, String(error.message), seconds > 0 ? seconds : null)
    }
  } catch {
    // not JSON
  }
  const asleep = [502, 503, 504].includes(status)
  return new ApiError(asleep ? 'UNREACHABLE' : 'UNKNOWN', status, `HTTP ${status}`)
}
